"""Responde con GPT web (scripts/gpt-consulta.mjs) las preguntas que deja `empleados-expertos.yml` y abre sus issues.

GitHub Models se retiró el 30/07/2026, así que el workflow ya no consulta a nadie: mide y sube `pregunta.txt` en el
artefacto `empleados-<rol>`. Esta parte corre en el PC (tarea web-escritor-expertos), con la sesión de ChatGPT de
un Edge abierto. Solo lee runs de main. Un run se da por hecho cuando sus issues están publicadas; si falla, se
reintenta en la pasada siguiente mientras el artefacto exista.

    python scripts/expertos_gpt.py [--puerto 9262] [--run ID] [--dry]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import empleados_expertos as emp  # noqa: E402
import gh_listas  # noqa: E402

ROOT = emp.ROOT
ESTADO = ROOT / '.local' / 'expertos-gpt' / 'hechos.json'
CONSULTA = ROOT / 'scripts' / 'gpt-consulta.mjs'
PLAZO = 30 * 60


def gh(*args):
    return emp._gh(*args)


def consultar(pregunta, puerto):
    r = subprocess.run(['node', str(CONSULTA)], cwd=ROOT, input=pregunta, capture_output=True, text=True,
                       encoding='utf-8', timeout=PLAZO, env=dict(os.environ, GPT_PUERTO=str(puerto), GPT_PROCESO='expertos'))
    if r.returncode:
        raise RuntimeError(f'gpt-consulta código {r.returncode}: {r.stderr[:300]}')
    return r.stdout


def recientes(*filtro):
    return gh_listas.ultimas(gh, 'run', 'list', '--workflow', 'empleados-expertos.yml', *filtro,
                             '--status', 'success', '--json', 'databaseId', n=30)


def el_run(pedido):
    """El run pedido, si es uno reciente y correcto del workflow: otro no trae una pregunta nuestra."""
    for r in recientes():
        if r['databaseId'] == pedido:
            return [r['databaseId']]
    raise SystemExit('ese run no está entre los 30 últimos correctos de empleados-expertos.yml')


def pendientes(hechos):
    """Runs de main con pregunta aún sin responder, del más antiguo al más nuevo."""
    runs = recientes('--branch', 'main')
    return [r['databaseId'] for r in reversed(runs) if str(r['databaseId']) not in hechos]


def rol_del_artefacto(run):
    """Rol del artefacto vivo del run, o None si caducó o no lo hubo."""
    for a in gh_listas.rest_todas(lambda r: json.loads(gh('api', r)),
                                  f'repos/{{owner}}/{{repo}}/actions/runs/{int(run)}/artifacts', 'artifacts'):
        m = re.fullmatch(r'empleados-([a-z]+)', a['name'])
        if m and m.group(1) in emp.ROLES and not a['expired']:
            return m.group(1)
    return None


def escribir(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix('.tmp')
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, ruta)


def responder(run, puerto, dry=False):
    """Publica las issues de un run. Devuelve un texto con el resultado; lanza si hay que reintentarlo."""
    rol = rol_del_artefacto(run)
    if not rol:
        return 'sin artefacto'
    with tempfile.TemporaryDirectory() as d:
        gh('run', 'download', str(int(run)), '-n', f'empleados-{rol}', '-D', d)
        f = Path(d) / 'pregunta.txt'
        if not f.exists():
            return 'sin pregunta'   # runs anteriores a este flujo
        # Guardadas antes de publicar: preguntar otra vez tras un fallo a medias daría otros títulos y duplicaría issues.
        guardadas = ESTADO.parent / f'propuestas-{int(run)}.json'
        if guardadas.exists():
            props = json.loads(guardadas.read_text(encoding='utf-8'))
        else:
            props = emp.propuestas(consultar(f.read_text(encoding='utf-8'), puerto))
            if not dry:
                escribir(guardadas, props)
    emp.DATOS.mkdir(parents=True, exist_ok=True)
    creadas = emp.publicar(props, rol, 'GPT web', dry)
    return f'{rol}: {len(creadas)} issues' + ''.join(f'\n- {t}' for t in creadas)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--puerto', type=int, default=9262)
    p.add_argument('--run', type=int, help='solo este run (de cualquier rama: para probar antes de fusionar)')
    p.add_argument('--dry', action='store_true', help='consulta, pero no crea issues ni marca el run')
    a = p.parse_args(argv)
    if not CONSULTA.exists():
        print('sin scripts/gpt-consulta.mjs en este árbol: nada que hacer')
        return 0
    hechos = json.loads(ESTADO.read_text(encoding='utf-8')) if ESTADO.exists() else {}
    fallos = 0
    for run in el_run(a.run) if a.run else pendientes(hechos):
        try:
            resultado = responder(run, a.puerto, a.dry)
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
            fallos += 1
            print(f'{run}: FALLO, se reintentará: {type(e).__name__}: {str(e)[:300]}', flush=True)
            continue
        print(f'{run}: {resultado}', flush=True)
        if not a.dry:
            hechos[str(run)] = resultado.splitlines()[0]
            escribir(ESTADO, hechos)
            (ESTADO.parent / f'propuestas-{run}.json').unlink(missing_ok=True)
    return 1 if fallos else 0


if __name__ == '__main__':
    sys.exit(main())
