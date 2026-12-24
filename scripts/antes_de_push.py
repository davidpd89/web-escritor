#!/usr/bin/env python3
"""Un solo comando antes de empujar: contratos base + los de lo tocado + `--check` de los builders afectados.

Por qué (15-16/12/2026, 127 informes y registros de trabajadores): los mismos tropiezos costaban una vuelta de CI de
~30 min cada uno y dependían de que el trabajador se acordara de correr cada cosa:
  - tests no repetidos tras un rebase (7 informes);
  - PR que caían en content-indexes por no regenerar la salida de un build-*.py (8);
  - scripts con una ruta de escritura libre por la línea de órdenes, que Sonar rechaza (S8707, 9).

Pasos (se detiene al contar todos los fallos, no al primero):
  1. base:       los contratos rápidos que fallaban más en la puerta (reparar_en_origen, cobertura, gh_listas);
  2. tocados:    scripts/puerta_previa.py (los contratos que nombran lo cambiado);
  3. builders:   `--check` de los builders de salida versionada si el diff toca HTML, data/ o builders; con --completo
                 también la cadena de generados (materializar_generados --asegurar y sus --check);
  4. sonar:      rutas de escritura que llegan por argumentos en scripts/ y qa/ sin acotar.
Al pasar, anota HEAD + origin/main en .local/antes_de_push.json: el gancho pre-push no repite lo que ya pasó para ese
mismo commit y esa misma base, y SÍ lo repite tras un rebase (la base o el commit cambian).

  python scripts/antes_de_push.py              # rápido (lo normal)
  python scripts/antes_de_push.py --completo   # además la cadena de generados (minutos la primera vez)
  python scripts/antes_de_push.py --desde-gancho   # lo que corre git push (salta si ya pasó para este HEAD)
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado  # noqa: E402  (lector único de listas de rutas de git, CI-027)
import cerrojo_build_pesado as cerrojo  # noqa: E402  (tope calculado y un solo build pesado a la vez)
BASE_TESTS = ('tests/test_reparar_en_origen.py', 'tests/test_check_reading_data_cobertura.py', 'tests/test_gh_listas.py')
# Builders cuya salida está versionada y se comprueban solos (segundos). Son pasos de content-index-check.yml.
BUILDERS_VERSIONADOS = (
    ('scripts/build-feed.py', '--check'),
    ('scripts/build-event-calendars.py', '--check'),
    ('scripts/build-article-tools.py', '--check'),
    ('scripts/build-public-editorial-facts.py', '--check'),
)
# Con --completo: materializan lo generado (en caché por huella) y comprueban su cadena.
CADENA_GENERADOS = (
    ('scripts/materializar_generados.py', '--asegurar'),
    ('scripts/build-page-order.py', '--check'),
    ('scripts/build-site-shell.py', '--check'),
    ('scripts/build-sitemap.py', '--check'),
    ('scripts/check-asset-versions.py',),
)
TOCA_BUILDERS = re.compile(r'\.html(\.tmpl)?$|^data/|^scripts/(build-|templates/|site_shell|sitemap_urls)|^assets/.*\.(js|css)$')
PLAZO_S = int(os.environ.get('ANTES_DE_PUSH_PLAZO_S', '600'))
MARCA = RAIZ / '.local' / 'antes_de_push.json'
# Tope de TODA la puerta (17/12, a2b: el gancho pensado para <10 s tardó >20 min con la RAM saturada): el doble de lo que
# tardó la anterior (registrado junto al cerrojo), mínimo 120 s; sin historial, 300 s. Pasado el tope, el gancho no
# bloquea el push: la cubre Actions.
TOPE_MINIMO_S, TOPE_DEFECTO_S = 120, 300
_LIMITE: list[float] = []     # instante (monotonic) en que se agota el tope; vacío = sin tope

# S8707: una opción de salida/ruta que llega por la línea de órdenes y se usa sin acotar.
OPCION_RUTA = re.compile(r"""add_argument\(\s*['"]--?(?:out|output|salida|informe|json|dir|directory|dest|destino|ruta|path|file|fichero|report|datos|desde-datos)\b""")  # 24/12: --datos (#2848)
ARGV_JS = re.compile(r'process\.argv')
ACOTA_PY = re.compile(r'basename\(|realpath\(|is_relative_to\(|relative_to\(|sonar-ok')
ACOTA_JS = re.compile(r'path\.basename\(|path\.relative\(|startsWith\(|sonar-ok')
ESCRIBE_JS = re.compile(r'writeFile(?:Sync)?\(|mkdir(?:Sync)?\(|createWriteStream\(')


def git(*args: str, cwd: Path = RAIZ) -> str:
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          check=False).stdout.strip()


def cambiados(base: str = 'origin/main', cwd: Path = RAIZ) -> list[str]:
    desde = git('merge-base', 'HEAD', base, cwd=cwd) or base
    vivos = git_estado.nombres(cwd, 'diff', '--name-only', '--diff-filter=d', desde, check=False) or []
    sueltos = [ruta for estado, ruta in git_estado.entradas(cwd) if estado == '??']   # lo no versionado y no ignorado
    return sorted(set(vivos) | set(sueltos))


def rutas_libres_por_cli(rutas: list[str], raiz: Path = RAIZ) -> list[str]:
    """Ficheros de scripts/ y qa/ que toman una ruta de salida de la línea de órdenes sin acotarla (Sonar S8707).

    Se mira el fichero entero (no solo el diff): acotar en otra función del mismo fichero basta. Para dejar pasar un
    caso razonado, un comentario `sonar-ok: motivo` en el fichero.
    """
    malos = []
    for ruta in rutas:
        if not re.match(r'^(scripts|qa)/[^/]+\.(py|mjs)$', ruta) or not (raiz / ruta).is_file():
            continue
        texto = (raiz / ruta).read_text(encoding='utf-8', errors='replace')
        if ruta.endswith('.py'):
            if OPCION_RUTA.search(texto) and not ACOTA_PY.search(texto):
                malos.append(ruta)
        elif ARGV_JS.search(texto) and ESCRIBE_JS.search(texto) and not ACOTA_JS.search(texto):
            malos.append(ruta)
    return malos


def _correr(orden: tuple[str, ...], cwd: Path = RAIZ) -> tuple[str, int, float, str]:
    t = time.monotonic()
    cmd = [sys.executable, *orden]
    plazo = min(PLAZO_S, max(1.0, _LIMITE[0] - t)) if _LIMITE else PLAZO_S
    # La salida va a un fichero y no a una tubería: un nieto que sobreviva al taskkill mantendría abierta la tubería y
    # communicate() no volvería nunca (17/12: el tope calculado no cortaba y el gancho seguía a los 473 s).
    with tempfile.TemporaryFile() as fuera:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=fuera, stderr=subprocess.STDOUT)
        try:
            rc = proc.wait(timeout=plazo)
            sobra = ''
        except subprocess.TimeoutExpired:
            cerrojo.matar_arbol(proc)      # el hijo y sus nietos (pytest, builders), no solo el primero
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=15)
            rc, sobra = 124, f'sin terminar en {plazo:.0f} s\n'
        fuera.seek(0)
        salida = sobra + fuera.read().decode('utf-8', errors='replace')
    return ' '.join(orden), rc, time.monotonic() - t, salida


def marca_actual(cwd: Path = RAIZ) -> dict:
    return {'head': git('rev-parse', 'HEAD', cwd=cwd), 'base': git('rev-parse', 'origin/main', cwd=cwd),
            'limpio': not git('status', '--porcelain', cwd=cwd)}


def ya_paso(cwd: Path = RAIZ, marca: Path = MARCA) -> bool:
    """¿Pasó esta misma combinación (commit, main) con el árbol limpio? Tras un rebase cambia y se repite."""
    try:
        previa = json.loads(marca.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    actual = marca_actual(cwd)
    return bool(actual['limpio'] and previa.get('head') == actual['head'] and previa.get('base') == actual['base'])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('--completo', action='store_true', help='también la cadena de generados')
    ap.add_argument('--desde-gancho', action='store_true', help=argparse.SUPPRESS)
    ap.add_argument('--base', default='origin/main')
    a = ap.parse_args(argv)
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding='utf-8', errors='replace')
    if a.desde_gancho and ya_paso():
        print('[antes_de_push] ya pasó para este commit y esta base: no se repite')
        return 0

    os.environ.setdefault(cerrojo.ENV_LLAMANTE, 'antes_de_push')   # los builds pesados delegan en Actions si el cerrojo no se libera
    tope = cerrojo.tope_s('antes-de-push', TOPE_DEFECTO_S, TOPE_MINIMO_S)
    rutas = cambiados(a.base)       # git, con la máquina cargada, también tarda: el reloj del tope arranca después
    t_inicio = time.monotonic()
    _LIMITE[:] = [t_inicio + tope]
    trabajos: list[tuple[str, ...]] = [('-m', 'pytest', *BASE_TESTS, '-q', '-x'), ('scripts/puerta_previa.py',)]
    if any(TOCA_BUILDERS.search(r) for r in rutas):
        trabajos += list(BUILDERS_VERSIONADOS)
    fallos: list[tuple[str, str]] = []
    with cf.ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 2)) as pool:
        for nombre, rc, s, salida in pool.map(_correr, trabajos):
            print(f'{"ok   " if rc == 0 else "FALLA"} {s:5.0f} s  {nombre}')
            if rc:
                fallos.append((nombre, salida))
    if a.completo and any(TOCA_BUILDERS.search(r) for r in rutas):
        for orden in CADENA_GENERADOS:      # en serie: cada paso lee lo que dejó el anterior
            nombre, rc, s, salida = _correr(orden)
            print(f'{"ok   " if rc == 0 else "FALLA"} {s:5.0f} s  {nombre}')
            if rc:
                fallos.append((nombre, salida))
                break
    agotados = [n for n, s in fallos if s.startswith('sin terminar en')]
    if agotados:
        print(f'\n[antes_de_push] TOPE DE LA PUERTA LOCAL AGOTADO ({tope:.0f} s = el doble de la anterior, mín. {TOPE_MINIMO_S} s): '
              f'sin terminar: {", ".join(agotados)}. Probable RAM saturada por otro build pesado '
              f'(`python scripts/cerrojo_build_pesado.py`).')
        if a.desde_gancho and len(agotados) == len(fallos):
            print('[antes_de_push] BUILD/PUERTA DELEGADA A ACTIONS: el push sigue (la puerta previa de la PR la cubre); '
                  'no se anota como pasada.')
            return 0
    libres = rutas_libres_por_cli(rutas)
    for ruta in libres:
        print(f'FALLA sonar: {ruta} toma una ruta de salida por la línea de órdenes sin acotarla (S8707): usa un '
              f'nombre fijo, os.path.basename o is_relative_to; o `sonar-ok: motivo` si es razonado')
    if fallos or libres:
        for nombre, salida in fallos:
            print(f'\n===== {nombre} =====\n{salida[-3000:]}')
        print('\n[antes_de_push] NO empujes: arregla lo de arriba (SKIP_PREPUSH=1 solo si es un falso positivo explicado).')
        return 1
    if not a.completo and any(TOCA_BUILDERS.search(r) for r in rutas) and not a.desde_gancho:
        print('aviso: tocas HTML/data/builders; la cadena de generados (content-indexes) solo se comprueba con --completo')
    cerrojo.registrar_duracion('antes-de-push', time.monotonic() - t_inicio)
    MARCA.parent.mkdir(exist_ok=True)
    MARCA.write_text(json.dumps(marca_actual()), encoding='utf-8')
    print('[antes_de_push] ok')
    return 0


if __name__ == '__main__':
    sys.exit(main())
