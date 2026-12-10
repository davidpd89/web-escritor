"""Pasos de un job de Actions en paralelo sin cambiar el texto de cada paso (10/12/2026).

Actions ejecuta los pasos de un job en serie. content-index-check sumaba así ~12 min en el grupo catálogo y ~10 en
páginas aunque cada chequeo es independiente y el runner tiene 4 núcleos. Este script hace dos cosas:

  lanzar   paso «Lanzar chequeos en paralelo»: lee el propio workflow, toma los `run` de los pasos posteriores de su
           grupo (if exacto `matrix.grupo == '<grupo>'`, sin `env`, `shell` ni expresiones) y los arranca a la vez en
           segundo plano. Cada resultado queda en $CI_FONDO_DIR/<clave>.{log,rc}.
  paso     shell del job (`defaults.run.shell: python scripts/ci_fondo.py paso {0}`): si el script del paso ya se
           lanzó, espera su resultado y reproduce su salida y código; si no (otro grupo, lanzador caído, condición
           extra), lo ejecuta en el momento con las mismas opciones que el bash por defecto de Actions.

El texto de cada paso no cambia: los contratos que comparan comandos entre workflows siguen valiendo, cada paso
conserva su nombre, su log y su rojo propios, y si el lanzador falla todo vuelve a correr en serie.
"""
import argparse
import concurrent.futures
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

BASH = ['bash', '--noprofile', '--norc', '-eo', 'pipefail']
PASO_LANZADOR = 'Lanzar chequeos en paralelo'
MAX_PARALELO = 8


def clave(texto):
    norm = '\n'.join(linea.rstrip() for linea in texto.replace('\r\n', '\n').strip().splitlines())
    return hashlib.sha1(norm.encode('utf-8')).hexdigest()[:16]


RAIZ = Path(__file__).resolve().parents[1]
WORKFLOWS = RAIZ / '.github' / 'workflows'


def _acotar(ruta, *bases):
    """Ruta de argv dentro de una de las bases permitidas (Sonar S8707/S8701: ruta de argv sin acotar)."""
    real = Path(ruta).resolve()
    for base in bases:
        if base and real.is_relative_to(Path(base).resolve()):
            return real
    raise SystemExit(f'ci_fondo: {ruta} fuera de {", ".join(str(b) for b in bases if b)}')


def _temporales():
    import tempfile
    return [os.environ.get('RUNNER_TEMP'), tempfile.gettempdir()]


def pasos_del_grupo(workflow, job, grupo, bases=None):
    import yaml
    ruta = _acotar(workflow, *(bases or [WORKFLOWS, *_temporales()]))
    pasos = yaml.safe_load(ruta.read_text(encoding='utf-8'))['jobs'][job]['steps']
    inicio = next((i for i, p in enumerate(pasos) if p.get('name') == PASO_LANZADOR), None)
    if inicio is None:
        return []
    elegidos = []
    for paso in pasos[inicio + 1:]:
        run = paso.get('run')
        if (not run or paso.get('if') != f"matrix.grupo == '{grupo}'" or 'env' in paso or 'shell' in paso
                or 'working-directory' in paso or '${{' in run):
            continue
        elegidos.append((paso.get('name', ''), run))
    return elegidos


def _vivo(pid):
    if pid <= 0:
        return False
    if os.name == 'nt':  # os.kill(pid, 0) en Windows envía CTRL_C_EVENT: en local se da por vivo
        return True
    try:
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def lanzar(args):
    destino = (_acotar(args.dir, *_temporales()) if args.dir
               else Path(os.environ.get('RUNNER_TEMP') or _temporales()[1]) / 'ci-fondo')
    destino.mkdir(parents=True, exist_ok=True)
    pasos = pasos_del_grupo(args.workflow, args.job, args.grupo)
    for nombre, run in pasos:
        k = clave(run)
        (destino / f'{k}.sh').write_text(run, encoding='utf-8')
        (destino / f'{k}.nombre').write_text(nombre, encoding='utf-8')
    proc = subprocess.Popen([sys.executable, os.path.abspath(__file__), '_supervisar', str(destino)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    (destino / 'supervisor.pid').write_text(str(proc.pid), encoding='utf-8')
    for k in (clave(run) for _n, run in pasos):
        (destino / f'{k}.lanzado').touch()
    if os.environ.get('GITHUB_ENV'):
        with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as env:
            env.write(f'CI_FONDO_DIR={destino}\n')
    print(f'{len(pasos)} chequeos de {args.grupo} lanzados en paralelo:')
    for nombre, _run in pasos:
        print(f'  - {nombre}')
    return 0


def _uno(destino, k):
    inicio = time.monotonic()
    with open(destino / f'{k}.log', 'wb') as log:
        rc = subprocess.call(BASH + [str(destino / f'{k}.sh')], stdin=subprocess.DEVNULL, stdout=log,
                             stderr=subprocess.STDOUT)
    (destino / f'{k}.seg').write_text(f'{time.monotonic() - inicio:.0f}', encoding='utf-8')
    tmp = destino / f'{k}.rc.tmp'
    tmp.write_text(str(rc), encoding='utf-8')
    tmp.replace(destino / f'{k}.rc')


def supervisar(destino):
    destino = Path(destino)
    claves = sorted(p.stem for p in destino.glob('*.sh'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(MAX_PARALELO, len(claves)))) as pool:
        list(pool.map(lambda k: _uno(destino, k), claves))
    return 0


def paso(args):
    script = _acotar(args.script, *_temporales())  # Actions escribe el `run` de cada paso en RUNNER_TEMP
    texto = script.read_text(encoding='utf-8')
    destino = Path(os.environ['CI_FONDO_DIR']) if os.environ.get('CI_FONDO_DIR') else None
    k = clave(texto)
    if destino and (destino / f'{k}.lanzado').exists():
        try:
            pid = int((destino / 'supervisor.pid').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pid = 0
        rc_f = destino / f'{k}.rc'
        while not rc_f.exists() and _vivo(pid):
            time.sleep(1)
        if rc_f.exists():
            sys.stdout.flush()
            with open(destino / f'{k}.log', 'rb') as log:
                sys.stdout.buffer.write(log.read())
            seg = (destino / f'{k}.seg').read_text(encoding='utf-8') if (destino / f'{k}.seg').exists() else '?'
            print(f'\n[ci_fondo] ejecutado en paralelo ({seg} s)')
            sys.stdout.flush()
            return int(rc_f.read_text(encoding='utf-8'))
        print('[ci_fondo] el lanzador se cayó sin resultado: se ejecuta aquí', flush=True)
    return subprocess.call(BASH + [str(script)])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='orden', required=True)
    p_l = sub.add_parser('lanzar')
    p_l.add_argument('--workflow', required=True)
    p_l.add_argument('--job', required=True)
    p_l.add_argument('--grupo', required=True)
    p_l.add_argument('--dir')
    p_p = sub.add_parser('paso')
    p_p.add_argument('script')
    p_s = sub.add_parser('_supervisar')
    p_s.add_argument('dir')
    args = parser.parse_args(argv)
    if args.orden == 'lanzar':
        return lanzar(args)
    if args.orden == '_supervisar':
        return supervisar(args.dir)
    return paso(args)


if __name__ == '__main__':
    sys.exit(main())
