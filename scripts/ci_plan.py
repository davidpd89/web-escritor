#!/usr/bin/env python3
"""Plan de CI por job: decide ANTES de arrancar los runners pesados si una suite de navegador corre y con cuántos shards.

Hasta el 02/12/2026 cada shard (reflow 8, pa11y 4, lighthouse, regresión visual) arrancaba su runner, hacía un
checkout completo del repo (~46.000 ficheros) y solo entonces un paso decidía si había algo que medir. Una PR de
documentación ocupaba 14 runners para nada, y una PR de contenido generado (una muestra de ≤63 páginas) repartía esa
muestra en 8 runners de reflow con su instalación completa cada uno. Con la cola de Actions saturada, cada runner
inútil retrasaba las PR que sí lo necesitaban.

Este script corre en un job ligero (`plan`: checkout de `scripts/` sin blobs) y los jobs pesados lo leen en su `if:`
de job y en su matriz. Reutiliza las reglas que ya decidían dentro de los shards, sin duplicarlas:

- `scripts/ci-select-reflow.py`: qué cambios afectan al reflow y si basta con ≤40 páginas sueltas.
- `scripts/ci_content_lane.py`: si la PR es solo contenido generado (muestra de páginas).
- Las expresiones de relevancia de pa11y, lighthouse y regresión visual (las mismas que sus pasos `changes`).

Igual que la vía de contenido, en Actions se ejecuta la copia de la rama BASE (`git archive`): una PR no puede cambiar
las reglas que deciden cómo se la audita. Falla hacia lo seguro: un evento que no es pull_request, un diff que no se
puede calcular o un plan que no llega a escribir salidas (el `if:` de job compara con 'false') = suite completa.

  SUITE=reflow python scripts/ci_plan.py    # escribe run=, shards=, total=, lane=, detail_budget= en $GITHUB_OUTPUT

Entorno: SUITE, EVENT_NAME, BASE_SHA, HEAD_SHA, HEAD_REF, LANE_ROOT (checkout de la PR; por defecto este repo).
"""
from __future__ import annotations

import ast
import fnmatch
import importlib.util
import json
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado  # noqa: E402  (CI-027: rutas de git leídas con -z)

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('LANE_ROOT') or HERE.parent)


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reflow_selector = _load('ci_select_reflow', 'ci-select-reflow.py')
content_lane = _load('ci_content_lane', 'ci_content_lane.py')
cache_bust = _load('ci_cache_bust', 'ci_cache_bust.py')

# Mismas expresiones que los pasos `changes` de cada workflow (que siguen ahí como segunda comprobación).
RELEVANT = {
    'pa11y': re.compile(r'\.html$|^assets/.*\.(css|js|mjs)$|^data/(content-registry|navigation)\.json$'
                        r'|^scripts/build-[^/]*\.py$|^scripts/site_shell\.py$|^scripts/pa11y_urls\.py$|^\.pa11yci$'
                        r'|^sitemap\.xml$|^\.github/workflows/pa11y-baseline\.yml$|^package(?:-lock)?\.json$'),
    'lighthouse': re.compile(r'\.(html|css|js)$|^assets/|^manifest\.json$|^service-worker\.js$|^lighthouserc\.json$'
                             r'|^\.github/workflows/lighthouse-ci\.yml$|^package(?:-lock)?\.json$'),
    'visual': re.compile(r'\.html$|^assets/|^script\.js$|^qa/visual-regression-browser\.mjs$|^qa/visual-baselines/'
                         r'|^qa/visual-regression-routes\.json$|^\.github/workflows/visual-regression-qa\.yml$|^package(?:-lock)?\.json$'),
}
# package.json / package-lock.json fijan las versiones de pa11y, Lighthouse y Playwright: cambiarlas cambia la
# medida aunque no se toque ninguna página (CI-007 de la auditoría de Actions, 06/12).
# Archivos del propio plan: tocarlos ejecuta todas las suites (el cambio se prueba con la copia de la base, pero así
# la PR que modifica el plan no se queda sin medir nada).
# scripts/ci_relevante.py es el selector de los pasos `changes`: un fallo suyo saltaría las suites (Codex #1885).
PLAN_FILES = ('scripts/ci_plan.py', '.github/workflows/ci-plan.yml', 'scripts/ci_relevante.py', 'scripts/ci_cache_bust.py')

# Rutas fijas que mide cada suite (06/12/2026). Si la PR solo toca páginas HTML sueltas (la misma condición que pa11y:
# nada compartido, ninguna borrada, ≤40), Lighthouse (12 URL x 3 pasadas) y la regresión visual (8 rutas x 3 tamaños)
# miden solo sus rutas que la PR toca; si no toca ninguna, no arrancan. Se leen de la base, como el resto del plan.
SUITE_ROUTES = {
    'lighthouse': 'lighthouserc.json',
    'visual': 'qa/visual-regression-routes.json',
}


def suite_routes(suite: str, text: str) -> list[str]:
    """Rutas fijas de la suite a partir de su configuración; [] si no se reconocen (= suite completa)."""
    if suite == 'lighthouse':
        urls = json.loads(text)['ci']['collect']['url']
        return [u[len('http://localhost'):] or '/' for u in urls if u.startswith('http://localhost/')]
    # Manifiesto único (CI-032): uno ilegible o raro lanza ValueError y el plan corre la suite completa.
    rutas = [r['route'] for r in json.loads(text)['routes']]
    if not rutas or len(set(rutas)) != len(rutas) or not all(isinstance(r, str) and r.startswith('/') for r in rutas):
        raise ValueError(f'manifiesto visual inválido: {rutas!r}')
    return rutas

# Shards de la auditoría completa. Cada run de reflow recorre un presupuesto fijo de fichas desde un cursor (#1715). En
# una PR el presupuesto es menor (DETAIL_BUDGET_PR, ~1/60 del catálogo de 17.000 como la antigua franja K=60) y se
# reparte en 4 shards: las fichas salen de la misma plantilla y medir muchas por PR costaba horas de runner. Las
# páginas sueltas, los índices y las 5 fichas más pesadas de cada tipo se auditan siempre; main y la auditoría
# nocturna (03:17) siguen con el presupuesto completo.
# 03/12: el reflow mide 3 rutas a la vez por runner (REFLOW_CONCURRENCY, x2,2 con informes idénticos), así que
# 4 shards en main y 2 en una PR tardan lo mismo que 8 y 4 y dejan libres la mitad de los runners.
FULL_SHARDS = {'reflow': 4, 'pa11y': 4}
PR_SHARDS = {'reflow': 2, 'pa11y': 4}
DETAIL_BUDGET_MAIN, DETAIL_BUDGET_PR = 1000, 250

# Suite `indices` (content-index-check.yml, 06/12/2026): 100 jobs medidos de 4,8 min de media, tres por PR aunque la
# PR solo toque docs, tests o scripts de CI (23 de 35 PR fusionadas). Cada grupo de la matriz corre solo si algún
# fichero cambiado puede afectar a sus chequeos; el resto se informa con el mismo nombre de check sin arrancar nada.
# - `general` corre siempre: check-secrets recorre todo lo versionado (una clave en docs/ también cuenta).
# - No publicado (nunca lo lee un chequeo de catálogo o páginas): .ci/, docs/, tests/, *.md de la raíz y .github/
#   salvo el propio workflow y las acciones (materializar).
# - scripts/*.py de primer nivel: solo cuenta si es alcanzable desde los pasos del grupo o la acción materializar
#   (cierre por mención del nombre del módulo, sobreaproxima: ante la duda, relevante). Un script nuevo solo puede
#   hacerse alcanzable cambiando otro alcanzable o el workflow, que ya cuentan.
# - Cualquier otro fichero (HTML, data/, assets/, subcarpetas de scripts/, plantillas…): relevante para todos.
INDICES_WF = '.github/workflows/content-index-check.yml'
INDICES_ACCION = '.github/actions/materializar/action.yml'
INDICES_SIEMPRE = ('general',)
INDICES_NO_PUBLICADO = re.compile(
    r'^\.ci/|^docs/|^tests/|^[^/]+\.md$|^\.github/(?!workflows/content-index-check\.yml$|actions/)')
_GRUPO_PASO = re.compile(r"matrix\.grupo == '(\w+)'")


def git(*args: str) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def changed_files(base: str, head: str) -> list[str]:
    # -z y --no-renames (CI-027): una página publicada renombrada a docs/ trae sus dos extremos, no solo docs/.
    return git_estado.nombres(ROOT, 'diff', '--name-only', base, head or 'HEAD')


def tracked(head: str):
    """exists() para scope_routes sin blobs ni ficheros en disco: el plan solo tiene `scripts/` descargado."""
    def exists(path: str) -> bool:
        try:
            return bool(git_estado.nombres(ROOT, 'ls-tree', '--name-only', head or 'HEAD', '--', path))
        except subprocess.CalledProcessError:
            return False
    return exists


# Con prefijo literal (`build-*`, `reading*`): un `*.py` suelto es un recorrido de carpeta (tests, linters), no la
# carga de un script, y haría relevante todo scripts/.
_GLOB_PY = re.compile(r'(?<![\w-])([\w-]+[*?][\w*?-]*)\.py\b')


def _codigo(texto: str) -> str:
    """Lo que un script puede ejecutar o cargar: imports y literales de texto, sin comentarios ni docstrings.

    Los comentarios citan scripts que no se usan (materializar_generados explica por qué NO incluye reading-texts) y
    hinchaban el cierre. Si el texto no es Python válido se devuelve entero (ante la duda, relevante).
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')   # escapes inválidos de scripts ajenos: no son asunto del plan
            arbol = ast.parse(texto)
    except (SyntaxError, ValueError):
        return texto
    docstrings = {id(n.body[0].value) for n in ast.walk(arbol)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    partes = []
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            partes += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            partes += [n.module or ''] + [a.name for a in n.names]
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings:
            partes.append(n.value)
    return '\n'.join(partes)


def _sin_comentarios_yaml(texto: str) -> str:
    return '\n'.join(linea for linea in texto.splitlines() if not linea.lstrip().startswith('#'))


def alcanzables(textos: list[str], scripts_dir: Path = HERE) -> set[str]:
    """Nombres (stem) de scripts/*.py citados desde `textos` (YAML) o, transitivamente, desde los scripts citados.

    Por mención en el código y no solo por import: cubre `import x`, `from x import`, `scripts/x.py` en un `run:`,
    `spec_from_file_location(..., 'x-y.py')`, tuplas de builders y globs como `scripts/build-*.py` (la clave de
    caché de materializar). Un nombre que coincida de más solo hace relevante un script más.
    """
    nombres: dict[str, set[str]] = {}
    for p in scripts_dir.glob('*.py'):
        for v in {p.stem, p.stem.replace('-', '_'), p.stem.replace('_', '-')}:
            nombres.setdefault(v, set()).add(p.stem)
    if not nombres:
        return set()
    rx = re.compile(r'(?<![\w-])(' + '|'.join(sorted(map(re.escape, nombres), key=len, reverse=True)) + r')(?![\w-])')
    stems = {s for ss in nombres.values() for s in ss}
    vistos: set[str] = set()
    pendientes = [_sin_comentarios_yaml(t) for t in textos]
    while pendientes:
        texto = pendientes.pop()
        hallados = {s for m in rx.finditer(texto) for s in nombres[m.group(1)]}
        for g in _GLOB_PY.finditer(texto):
            hallados |= {s for s in stems if fnmatch.fnmatchcase(s, g.group(1))}
        for stem in hallados - vistos:
            vistos.add(stem)
            pendientes.append(_codigo((scripts_dir / f'{stem}.py').read_text(encoding='utf-8', errors='replace')))
    return vistos


def textos_por_grupo(workflow: str, accion: str) -> dict[str, list[str]]:
    """Reparte los pasos de content-index-check por grupo; los pasos sin grupo (preparación) van a todos."""
    bloques = re.split(r'\n\s*- (?=name:|uses:)', workflow)
    grupos = list(dict.fromkeys(m.group(1) for b in bloques for m in [_GRUPO_PASO.search(b)] if m))
    textos = {g: [accion] for g in grupos}
    for bloque in bloques:
        m = _GRUPO_PASO.search(bloque)
        for g in ([m.group(1)] if m else grupos):
            textos[g].append(bloque)
    return textos


def plan_indices(files: list[str], workflow: str, accion: str, scripts_dir: Path = HERE) -> dict:
    textos = textos_por_grupo(workflow, accion)
    grupos, motivos = [], []
    for g, ts in textos.items():
        alc = None
        hits = []
        for f in files:
            if INDICES_NO_PUBLICADO.search(f):
                continue
            if re.fullmatch(r'scripts/[^/]+\.py', f):
                alc = alcanzables(ts, scripts_dir) if alc is None else alc
                if Path(f).stem not in alc:
                    continue
            hits.append(f)
        if g in INDICES_SIEMPRE or hits:
            grupos.append(g)
            motivos.append(f'{g}: ' + ('siempre' if not hits else ', '.join(hits[:3]) + (' …' if len(hits) > 3 else '')))
        else:
            motivos.append(f'{g}: nada que le afecte')
    return {'grupos': grupos, 'omitidos': [g for g in textos if g not in grupos], 'reason': ' | '.join(motivos)}


def plan(suite: str, event: str, base: str, head: str, ref: str, *,
         files: list[str] | None = None, lane: str | None = None, exists=None, leer=None) -> dict:
    """Devuelve {'run': bool, 'shards': [...], 'lane': str, 'detail_budget': int, 'reason': str}.

    Con suite `indices`, además `grupos` (los que corren) y `omitidos`; vacíos = la matriz completa por defecto.
    """
    full = FULL_SHARDS.get(suite, 1)
    out = {'run': True, 'shards': list(range(full)), 'lane': 'full', 'detail_budget': DETAIL_BUDGET_MAIN, 'reason': '',
           'force': False, 'routes': [], 'grupos': [], 'omitidos': []}
    if event != 'pull_request' or not base:
        out['reason'] = f'evento {event or "desconocido"}: suite completa'
        return out
    try:
        files = changed_files(base, head) if files is None else files
    except subprocess.CalledProcessError as exc:
        out['reason'] = f'no se pudo calcular el diff ({exc.returncode}): suite completa'
        return out
    if lane is None:
        lane = content_lane.decide(event, base, head, ref)[0]
    out['lane'] = lane
    out['detail_budget'] = DETAIL_BUDGET_PR
    out['shards'] = list(range(PR_SHARDS.get(suite, 1)))
    if any(f in PLAN_FILES for f in files):
        # force: los selectores de cada workflow (changes/sel) no conocen los ficheros del plan y saltarían la
        # auditoría; con force=true la corren igual (Codex, #1724).
        return {**out, 'force': True, 'reason': 'la PR cambia el propio plan: suite completa'}

    if suite == 'cache-bust':
        return {**out, **plan_cache_bust(base, head, leer=leer)}

    if suite == 'indices':
        leer = leer or (lambda path: git('show', f'{base}:{path}'))
        try:
            workflow, accion = leer(INDICES_WF), leer(INDICES_ACCION)
        except (subprocess.CalledProcessError, OSError) as exc:
            return {**out, 'reason': f'no se pudo leer {INDICES_WF} de la base ({exc}): todos los grupos'}
        return {**out, **plan_indices(files, workflow, accion)}

    if suite == 'reflow':
        run, reason = reflow_selector.classify(files)
        if not run:
            return {**out, 'run': False, 'shards': [0], 'reason': reason}
        scoped = reflow_selector.scope_routes(files, exists=exists or tracked(head))
        if lane == 'content' or scoped:
            # ≤63 páginas (vía de contenido) o ≤41 (páginas sueltas): un shard; repartirlas en 8 costaba 8 instalaciones.
            return {**out, 'shards': [0], 'reason': reason + f' | {"vía de contenido" if lane == "content" else f"{len(scoped)} ruta(s)"}: 1 shard'}
        return {**out, 'reason': reason}

    rx = RELEVANT[suite]
    hits = [f for f in files if rx.search(f)]
    if suite == 'lighthouse' and lane == 'content':
        # Ninguna URL de lighthouserc.json es una ficha ni un índice generado (mismo criterio que el workflow).
        return {**out, 'run': False, 'shards': [0], 'reason': 'solo contenido generado: lighthouse no mide esas páginas'}
    if not hits:
        return {**out, 'run': False, 'shards': [0], 'reason': f'{len(files)} fichero(s), ninguno de lo que mide {suite}'}
    if suite == 'pa11y' and lane == 'content':
        # La muestra de la vía de contenido la audita entera un shard.
        return {**out, 'shards': [0], 'reason': 'vía de contenido: 1 shard'}
    if suite == 'pa11y' and all(reflow_selector.page_route(f) for f in hits):
        # Solo páginas HTML sueltas (≤40, ninguna borrada, nada compartido: CSS, JS, datos, generadores, .pa11yci):
        # se auditan esas páginas y la portada en un shard, en vez de la muestra del sitemap en 4 (15-40 min por PR).
        scoped = reflow_selector.scope_routes(files, exists=exists or tracked(head))
        if scoped:
            return {**out, 'shards': [0], 'routes': scoped, 'reason': f'{len(scoped)} página(s) sueltas: 1 shard'}
    if suite in SUITE_ROUTES and all(reflow_selector.page_route(f) for f in hits):
        scoped = reflow_selector.scope_routes(files, exists=exists or tracked(head))
        if scoped:
            leer = leer or (lambda path: git('show', f'{base}:{path}'))
            try:
                propias = suite_routes(suite, leer(SUITE_ROUTES[suite]))
            except (subprocess.CalledProcessError, OSError, ValueError, KeyError, TypeError) as exc:
                return {**out, 'reason': f'no se pudieron leer las rutas de {suite} de la base ({exc}): suite completa'}
            # scope_routes añade la portada como centinela; aquí solo cuenta si la PR la toca.
            tocadas = {reflow_selector.page_route(f) for f in files}
            mias = [r for r in propias if r in tocadas]
            if propias and not mias:
                return {**out, 'run': False, 'shards': [0],
                        'reason': f'{len(tocadas)} página(s) sueltas, ninguna de las que mide {suite}'}
            if mias:
                return {**out, 'shards': [0], 'routes': mias,
                        'reason': f'{len(mias)} de sus {len(propias)} ruta(s) tocadas: ' + ', '.join(mias)}
    return {**out, 'reason': 'cambios relevantes: ' + ', '.join(hits[:5]) + (' …' if len(hits) > 5 else '')}


def workflow_de(ref: str) -> str | None:
    """`github.workflow_ref` (owner/repo/.github/workflows/x.yml@refs/...) → .github/workflows/x.yml."""
    m = re.search(r'(\.github/workflows/[^@/]+\.ya?ml)@', ref or '')
    return m.group(1) if m else None


def plan_cache_bust(base: str, head: str, *, workflow: str | None = None, leer=None, estados=None, diff=None,
                    manifiesto=None) -> dict:
    """CI-035: si las páginas de la PR solo cambian el `?v=` de un asset, ¿se habría disparado el workflow sin ellas?

    Puerta de los workflows opcionales que filtran por `paths` con rutas de páginas: con un bump de versión de un
    JS/CSS compartido arrancaban ~60 a la vez por 234 páginas que no cambiaban. Ante cualquier duda (diff ilegible,
    manifiesto que no cuadra, `paths` que no se sabe leer), corre.
    """
    workflow = workflow or workflow_de(os.environ.get('WORKFLOW_REF', ''))
    if not workflow:
        return {'reason': 'sin WORKFLOW_REF: corre'}
    rango = f'{base}...{head or "HEAD"}'  # como el filtro `paths` de GitHub: desde la base común
    try:
        if estados is None:
            estados = cache_bust.estados_git(ROOT, rango)
        n_html = sum(cache_bust.es_html(f) for f in estados)
        if not n_html:
            return {'reason': 'la PR no cambia páginas: corre como siempre'}
        if n_html > cache_bust.MAX_HTML:
            # Traer los blobs de una regeneración completa en cada workflow costaría más que lo que ahorra.
            return {'reason': f'{n_html} páginas (> {cache_bust.MAX_HTML}): corre sin clasificar'}
        if diff is None:
            diff = git('diff', '--no-renames', '--no-color', '--no-ext-diff', '-U0', rango, '--', '*.html', '*.htm')
        if manifiesto is None:
            manifiesto = json.loads(git('show', f'{head or "HEAD"}:{cache_bust.MANIFIESTO}'))
        clase = cache_bust.clasificar(estados, diff, manifiesto)
        if not clase:
            return {'reason': 'las páginas cambian algo más que el ?v= de un asset: corre'}
        leer = leer or (lambda path: git('show', f'{base}:{path}'))
        filtro = cache_bust.filtro_pull_request(leer(workflow))
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
        return {'reason': f'no se pudo clasificar ({exc}): corre'}
    resto = cache_bust.efectivos(estados, clase)
    assets = ', '.join(f'{a} {v[0]}→{v[1]}' for a, v in sorted(clase['assets'].items()))
    paginas = len(clase['paginas'])
    if cache_bust.dispara(filtro, resto):
        return {'reason': f'{paginas} página(s) solo con ?v= ({assets}), pero el resto del diff toca {workflow}: corre'}
    return {'run': False, 'shards': [0],
            'reason': f'{paginas} página(s) solo con ?v= ({assets}) y nada más de lo que mide {workflow}: no corre'}


def main() -> int:
    suite = os.environ.get('SUITE', '')
    if suite not in FULL_SHARDS and suite not in RELEVANT and suite not in ('indices', 'cache-bust'):
        print(f'SUITE desconocida: {suite!r}', file=sys.stderr)
        return 2
    result = plan(suite, os.environ.get('EVENT_NAME', ''), os.environ.get('BASE_SHA', ''),
                  os.environ.get('HEAD_SHA', ''), os.environ.get('HEAD_REF', ''))
    run = 'true' if result['run'] else 'false'
    print(f"{suite}: run={run} shards={result['shards']} lane={result['lane']} | {result['reason']}")
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
            fh.write(f"run={run}\nshards={json.dumps(result['shards'])}\ntotal={len(result['shards'])}\n"
                     f"lane={result['lane']}\ndetail_budget={result['detail_budget']}\n"
                     f"force={'true' if result.get('force') else 'false'}\n"
                     f"routes={','.join(result.get('routes') or [])}\n"
                     f"grupos={json.dumps(result['grupos']) if result['grupos'] else ''}\n"
                     f"omitidos={json.dumps(result['omitidos'])}\n")
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(f"### Plan de CI ({suite}): {'se ejecuta' if result['run'] else 'no aplica'}, "
                     f"{len(result['shards'])} shard(s)\n{result['reason']}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
