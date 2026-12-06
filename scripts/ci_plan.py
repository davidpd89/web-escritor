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

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('LANE_ROOT') or HERE.parent)


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reflow_selector = _load('ci_select_reflow', 'ci-select-reflow.py')
content_lane = _load('ci_content_lane', 'ci_content_lane.py')

# Mismas expresiones que los pasos `changes` de cada workflow (que siguen ahí como segunda comprobación).
RELEVANT = {
    'pa11y': re.compile(r'\.html$|^assets/.*\.(css|js|mjs)$|^data/(content-registry|navigation)\.json$'
                        r'|^scripts/build-[^/]*\.py$|^scripts/site_shell\.py$|^scripts/pa11y_urls\.py$|^\.pa11yci$'
                        r'|^sitemap\.xml$|^\.github/workflows/pa11y-baseline\.yml$'),
    'lighthouse': re.compile(r'\.(html|css|js)$|^assets/|^manifest\.json$|^service-worker\.js$|^lighthouserc\.json$'
                             r'|^\.github/workflows/lighthouse-ci\.yml$'),
    'visual': re.compile(r'\.html$|^assets/|^script\.js$|^qa/visual-regression-browser\.mjs$|^qa/visual-baselines/'
                         r'|^\.github/workflows/visual-regression-qa\.yml$'),
}
# Archivos del propio plan: tocarlos ejecuta todas las suites (el cambio se prueba con la copia de la base, pero así
# la PR que modifica el plan no se queda sin medir nada).
# scripts/ci_relevante.py es el selector de los pasos `changes`: un fallo suyo saltaría las suites (Codex #1885).
PLAN_FILES = ('scripts/ci_plan.py', '.github/workflows/ci-plan.yml', 'scripts/ci_relevante.py')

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


def git(*args: str) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def changed_files(base: str, head: str) -> list[str]:
    return [f for f in git('diff', '--name-only', base, head or 'HEAD').splitlines() if f.strip()]


def tracked(head: str):
    """exists() para scope_routes sin blobs ni ficheros en disco: el plan solo tiene `scripts/` descargado."""
    def exists(path: str) -> bool:
        try:
            return bool(git('ls-tree', '--name-only', head or 'HEAD', '--', path).strip())
        except subprocess.CalledProcessError:
            return False
    return exists


def plan(suite: str, event: str, base: str, head: str, ref: str, *,
         files: list[str] | None = None, lane: str | None = None, exists=None) -> dict:
    """Devuelve {'run': bool, 'shards': [...], 'lane': str, 'detail_budget': int, 'reason': str}."""
    full = FULL_SHARDS.get(suite, 1)
    out = {'run': True, 'shards': list(range(full)), 'lane': 'full', 'detail_budget': DETAIL_BUDGET_MAIN, 'reason': '',
           'force': False, 'routes': []}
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
    return {**out, 'reason': 'cambios relevantes: ' + ', '.join(hits[:5]) + (' …' if len(hits) > 5 else '')}


def main() -> int:
    suite = os.environ.get('SUITE', '')
    if suite not in FULL_SHARDS and suite not in RELEVANT:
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
                     f"routes={','.join(result.get('routes') or [])}\n")
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(f"### Plan de CI ({suite}): {'se ejecuta' if result['run'] else 'no aplica'}, "
                     f"{len(result['shards'])} shard(s)\n{result['reason']}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
