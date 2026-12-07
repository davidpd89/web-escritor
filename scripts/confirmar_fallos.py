#!/usr/bin/env python3
"""Repite una vez, sobre la misma revisión, los ficheros de contratos que fallaron en la puerta.

`FALLA: tests/...` es lo que lee publish-radar-refresh.py (fallo_determinista) para no reintentar la puerta entera y
lo que anota el libro de la noche para no repetir la carga con el mismo código. Bastaba un fallo suelto (un timeout,
un runner lento, una carrera entre los 4 procesos en paralelo) para marcar como determinista lo que no lo era y
parar la carga sin reintento (caso 12 de la revisión GPT, 25/11). Ahora solo es FALLA lo que falla dos veces seguidas
sobre la misma revisión; lo que pasa a la segunda sale como INESTABLE (aviso de Actions).

CI-028 (auditoría 06/12): en una PR de código, un INESTABLE ya no termina en verde. Los contratos corren sin red
(tests/sin_red), así que lo que falla y luego pasa es una carrera, estado compartido o presión de recursos, y la PR
puede ser quien la introduce. Rojo salvo que esté en tests/flaky-permitidos.json con motivo, issue y fecha de
caducidad sin vencer. Se imprime `FLAKY:` (no `FALLA:`, que la carga lee como determinista y no reintenta). En main,
en la carga (ramas automation/, solo datos) y en ejecuciones manuales sigue siendo aviso: allí nadie lo introdujo.
El resumen separa FALLA, TIMEOUT, FLAKY permitido y FLAKY bloqueante.

  python scripts/confirmar_fallos.py --modo script   LISTA   # python tests/test-x.py
  python scripts/confirmar_fallos.py --modo unittest LISTA   # python scripts/run-unittest-contract.py tests/test_x.py
  python scripts/confirmar_fallos.py --modo node     LISTA   # node tests/x.mjs

LISTA es un fichero con un test por línea (el `$logs/failed` del paso). Sale 1 si alguno falla dos veces.
"""
import argparse
import datetime
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

TIEMPO_S = 900  # un fichero colgado no se come el job: cuenta como fallo repetido
ROOT = Path(__file__).resolve().parents[1]
PERMITIDOS = ROOT / 'tests' / 'flaky-permitidos.json'
CAMPOS = ('test', 'motivo', 'issue', 'caduca')


def leer_permitidos(ruta=PERMITIDOS):
    """[{test, motivo, issue, caduca: AAAA-MM-DD}]. Un fichero ilegible no permite nada (falla hacia lo seguro)."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    if not isinstance(datos, list):
        return []
    return [e for e in datos if isinstance(e, dict) and all(isinstance(e.get(c), str) and e[c] for c in CAMPOS)]


def permitido(test, permitidos, hoy):
    for e in permitidos:
        try:
            vigente = datetime.date.fromisoformat(e['caduca']) >= hoy
        except ValueError:
            vigente = False
        if e['test'] == test and vigente:
            return True
    return False


def flaky_bloquea(entorno=None):
    """Solo en PR de código: la carga (automation/) no cambia código y en main/manual no hay a quién atribuirlo."""
    entorno = os.environ if entorno is None else entorno
    if entorno.get('FLAKY_BLOQUEA') in ('0', '1'):
        return entorno['FLAKY_BLOQUEA'] == '1'
    return (entorno.get('GITHUB_EVENT_NAME') in ('pull_request', 'merge_group')
            and not entorno.get('GITHUB_HEAD_REF', '').startswith('automation/'))


def orden(modo, fichero):
    if modo == 'script':
        return [sys.executable, fichero]
    if modo == 'unittest':
        return [sys.executable, 'scripts/run-unittest-contract.py', fichero]
    if modo == 'node':
        return ['node', fichero]
    raise ValueError(modo)


def pasa(modo, rc):
    # Solo rc 0. El rc 5 de unittest («NO TESTS RAN») también lo da un setUpClass roto (CPython #136442);
    # run-unittest-contract.py ya distingue los contratos que comprueban al importarse y devuelve 0 o 1.
    return rc == 0


def matar_arbol(pid):
    """El proceso y sus descendientes (servidores, navegadores que lanzó el contrato), como night-autorepair.py."""
    if os.name == 'nt':
        taskkill = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe')
        subprocess.run([taskkill, '/T', '/F', '/PID', str(pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass   # el grupo ya terminó


def ejecutar(cmd):
    # subprocess.run(timeout=) mata solo al hijo directo: un contrato colgado dejaba vivos a sus nietos (un servidor
    # en un puerto, un navegador) para los contratos siguientes del mismo job (R3-10 GPT, 25/11). En su propio
    # grupo de procesos, al vencer el plazo cae el árbol entero.
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                         encoding='utf-8', errors='replace', start_new_session=os.name != 'nt')
    try:
        salida, _ = p.communicate(timeout=TIEMPO_S)
        return p.returncode, salida
    except subprocess.TimeoutExpired as exc:
        matar_arbol(p.pid)
        try:
            resto, _ = p.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            resto = ''   # un nieto fuera del grupo sigue con la tubería: se abandona, no se espera
        return 124, f'sin terminar en {TIEMPO_S}s\n{resto or exc.output or ""}'


def confirmar(modo, ficheros, ejecutar=ejecutar, imprimir=print, timeouts=None):
    """Devuelve (fallan, inestables). Imprime `FALLA: f` solo para los que fallan también a la segunda."""
    fallan, inestables = [], []
    for f in dict.fromkeys(x.strip() for x in ficheros if x.strip()):
        rc, salida = ejecutar(orden(modo, f))
        if pasa(modo, rc):
            inestables.append(f)
            imprimir(f'::warning title=Contrato inestable::{f} falló y pasó al repetirlo sobre la misma revisión')
            imprimir(f'INESTABLE: {f}')
        else:
            fallan.append(f)
            if rc == 124 and timeouts is not None:
                timeouts.append(f)
            imprimir(f'::group::{f} (repetido)\n{salida}\n::endgroup::')
    for f in fallan:
        imprimir(f'FALLA: {f}')
    return fallan, inestables


def primera_salida(logs, f, lineas=40):
    if not logs:
        return ''
    try:
        texto = (Path(logs) / f'{Path(f).name}.log').read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''
    return '\n'.join(texto.splitlines()[-lineas:])


def clasificar(inestables, permitidos, hoy, bloquea):
    """(flaky_ok, flaky_rojo): fuera de la lista vigente es rojo solo donde bloquea (PR de código)."""
    rojo = [f for f in inestables if bloquea and not permitido(f, permitidos, hoy)]
    return [f for f in inestables if f not in rojo], rojo


def resumen(modo, fallan, timeouts, flaky_ok, flaky_rojo, logs=None, entorno=None):
    entorno = os.environ if entorno is None else entorno
    sha = entorno.get('GITHUB_SHA', '')[:12]
    filas = [('TIMEOUT' if f in timeouts else 'FALLA', f) for f in fallan]
    filas += [('FLAKY permitido', f) for f in flaky_ok] + [('FLAKY bloqueante', f) for f in flaky_rojo]
    if not filas:
        return ''
    texto = [f'### Contratos repetidos ({modo}, {sha})', '', '| clase | test |', '|---|---|']
    texto += [f'| {c} | `{f}` |' for c, f in filas]
    for f in flaky_rojo + flaky_ok:
        primera = primera_salida(logs, f)
        if primera:
            texto += ['', f'<details><summary>{f}: primera salida</summary>', '', '```text', primera, '```', '</details>']
    if flaky_rojo:
        texto += ['', 'Un FLAKY bloqueante se arregla (carrera, estado compartido) o, si no es de esta PR, se anota en '
                  '`tests/flaky-permitidos.json` con motivo, issue y caducidad.']
    return '\n'.join(texto) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--modo', choices=('script', 'unittest', 'node'), required=True)
    ap.add_argument('--logs', help='directorio con <fichero>.log de la primera pasada (para el resumen)')
    ap.add_argument('lista', type=Path)
    args = ap.parse_args(argv)
    if not args.lista.exists():
        return 0
    timeouts = []
    fallan, inestables = confirmar(args.modo, args.lista.read_text(encoding='utf-8').splitlines(), ejecutar=ejecutar, timeouts=timeouts)
    flaky_ok, flaky_rojo = clasificar(inestables, leer_permitidos(), datetime.date.today(), flaky_bloquea())
    for f in flaky_rojo:
        print(f'::error title=Contrato inestable en una PR::{f} falló y pasó al repetirlo; '
              f'no está en {PERMITIDOS.name} con caducidad vigente')
        print(f'FLAKY: {f}')
    texto = resumen(args.modo, fallan, timeouts, flaky_ok, flaky_rojo, args.logs)
    if texto and os.environ.get('GITHUB_STEP_SUMMARY'):
        try:
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
                fh.write(texto)
        except OSError:
            pass
    return 1 if fallan or flaky_rojo else 0


if __name__ == '__main__':
    sys.exit(main())
