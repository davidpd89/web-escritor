"""Por dónde va la carga, a la vista mientras corre.

25/12: el registro de un job de Actions no se puede leer por la API hasta que termina, y una carga de tres horas solo
se podía juzgar al final. Cada fase se apunta en `progreso.md` de la rama huérfana `carga-progreso` (sin flujos: no
lanza CI): https://github.com/davidpd89/web-escritor/blob/carga-progreso/progreso.md

Es información, no estado: nada la lee para decidir y un fallo al escribirla no toca la carga.
"""
import base64
import json
import os
import subprocess
import time
from datetime import datetime
from zoneinfo import ZoneInfo

RAMA, FICHERO = 'carga-progreso', 'progreso.md'
_LINEAS, _INICIO = [], time.monotonic()


def _gh(*args, entrada=None):
    return subprocess.run(['gh', 'api', *args], input=entrada, capture_output=True, text=True, encoding='utf-8',
                          timeout=30, check=True).stdout


def anotar(texto, gh=_gh):
    """Imprime la fase y, dentro de Actions, la sube. Nunca lanza."""
    minuto = (time.monotonic() - _INICIO) / 60
    linea = f'- {datetime.now(ZoneInfo("Europe/Madrid")):%H:%M} · min {minuto:.0f} · {texto}'
    print('[avance] ' + linea[2:], flush=True)
    _LINEAS.append(linea)
    repo, run = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GITHUB_RUN_ID')
    if not (repo and run and os.environ.get('GH_TOKEN')):
        return
    cuerpo = f'# Carga [{run}](https://github.com/{repo}/actions/runs/{run})\n\n' + '\n'.join(_LINEAS) + '\n'
    ruta = f'repos/{repo}/contents/{FICHERO}'
    try:
        sha = json.loads(gh(f'{ruta}?ref={RAMA}'))['sha']
        gh('--method', 'PUT', ruta, '--input', '-', entrada=json.dumps({
            'message': f'Carga {run}: {texto}'[:200], 'branch': RAMA, 'sha': sha,
            'content': base64.b64encode(cuerpo.encode('utf-8')).decode('ascii')}))
    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
        print(f'[avance] sin subir: {type(exc).__name__}', flush=True)
