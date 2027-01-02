#!/usr/bin/env python3
"""Vía rápida de contenido: decide si un cambio es solo contenido generado y qué páginas muestrear.

Un cambio es «contenido» si TODOS sus ficheros pasan `allowed_path` de scripts/publish-reading-refresh.py, la
misma política que deja publicar al bot (fichas, autores, editoriales, portadas, índices, pagefind). Entonces las
plantillas, el CSS y el JS no cambian: basta con auditar los índices y TODAS las páginas tocadas. La auditoría
completa sigue en main y cada noche.

Da `lane=full` (fail-closed): cualquier otro fichero, JS/CSS fuera de pagefind y del orden de páginas generado,
o no poder calcular el diff. Con más de MAX_PAGES páginas cambiadas se audita una muestra repartida por tipo de
página: sin cambios de código todas salen de la misma plantilla, y la auditoría completa de main de cada noche
recorre el resto. Hasta el 06/11 cada carga con libros nuevos tocaba `assets/page-order.generated.js` y más de 60
páginas, así que iba siempre por la vía completa (8 shards de reflow de 31-47 min).

En Actions se ejecuta la copia de la rama BASE de este script y de la política (`git archive`), con LANE_ROOT
apuntando al checkout del PR: un PR no puede cambiar las reglas que deciden cómo se le audita.

  python scripts/ci_content_lane.py            # en Actions: escribe lane= y routes= en $GITHUB_OUTPUT
  python scripts/ci_content_lane.py --globs    # los globs de paths-ignore equivalentes a la política

Entorno: EVENT_NAME, BASE_SHA, HEAD_SHA, HEAD_REF (github.head_ref || github.ref_name).
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import git_estado  # noqa: E402  (CI-027: rutas de git leídas con -z)

ROOT = Path(os.environ.get('LANE_ROOT') or Path(__file__).resolve().parents[1])
_spec = importlib.util.spec_from_file_location('reading_publication_policy',
                                               Path(__file__).resolve().parent / 'publish-reading-refresh.py')
_policy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_policy)
allowed_path = _policy.allowed_path

# Índices que pintan el catálogo entero: se auditan siempre que cambia contenido.
HUBS = ('/recomendaciones/', '/recomendaciones/autores/', '/recomendaciones/editoriales/')
MAX_PAGES = 60  # con más, muestra repartida por tipo (libros, autores, editoriales, páginas del índice)
EXECUTABLE = ('.js', '.mjs', '.css')
# JS que build-page-order.py deriva de los datos; content-indexes exige `build-page-order.py --check`.
GENERATED_JS = ('assets/page-order.generated.js',)

# Globs de GitHub equivalentes a la política (para paths-ignore de los workflows que no miden el catálogo).
# tests/test-ci-content-lane.py comprueba que cubren cada ruta permitida y que los workflows usan esta lista.
CONTENT_GLOBS = (
    'assets/page-order.generated.js',
    'assets/reading-market.json',
    'assets/reading-covers/isbn-*.webp',
    'assets/reading-audio/*.mp3',
    'assets/pinterest/feeds/*.xml',
    'data/reading-catalogue.json',
    'data/reading-catalogue/*.json',
    'data/reading-catalogue/libros/*.json',
    'data/reading-authors.json',
    'data/reading-publishers.json',
    'data/reading-intake-state.json',
    'data/reading-covers-store.json',
    'data/reading-author-links.json',
    'data/reading-authors-wikidata.json',
    'data/reading-premios.json',
    'data/reading-premios-palmares.json',
    'data/reading-amazon-audit.json',
    'data/reading-classification-gpt.json',
    'data/reading-classification-verdicts.json',
    'data/reading-pinterest-state.json',
    'data/reading-quarantine.json',
    'data/reading-reglas-por-reparar.json',
    'data/reading-pendientes.json',
    'data/reading-author-retirements.json',
    'data/reading-works.json',
    'data/reading-texts/*.json',
    'data/reading-audiolibros.json',
    'data/reading-pantalla.json',
    'data/reading-personas-fotos.json',
    'data/reading-publisher-logos.json',
    'data/reading-author-texts/*.json',
    'data/reading-publisher-texts/*.json',
    'data/reading-screen-texts/*.json',
    'data/reading-saga-texts/*.json',
    'data/atlas/libros-lugares.json', 'data/atlas/ciudades-libros.json', 'data/atlas/ciudades-wikidata.json', 'data/atlas/ciudades.json',
    'data/atlas-routes-manifest.json', 'atlas-literario/index.html', 'atlas-literario/*/index.html',
    'data/content-registry.json',
    'data/site-human-stats.generated.html',
    'data/site-human-stats.generated.json',
    'autor.html',
    'recomendaciones/index.html',
    'recomendaciones/autores/index.html',
    'recomendaciones/editoriales/index.html',
    'recomendaciones/libros/*/index.html',
    'recomendaciones/pagina/*/index.html',
    'recomendaciones/tarjetas/*.json',
    'recomendaciones/autores/*/index.html',
    'recomendaciones/autores/pagina/*/index.html',
    'recomendaciones/autores/*/pagina/*/index.html',  # autor con más de una página de libros (como las editoriales)
    'recomendaciones/editoriales/*/index.html',
    'recomendaciones/editoriales/pagina/*/index.html',
    'recomendaciones/editoriales/*/pagina/*/index.html',
    'recomendaciones/sagas/index.html', 'recomendaciones/sagas/*/index.html', 'recomendaciones/sagas/pagina/*/index.html', 'recomendaciones/traductores/pagina/*/index.html', 'recomendaciones/ilustradores/pagina/*/index.html', 'recomendaciones/narradores/pagina/*/index.html', 'recomendaciones/actores/pagina/*/index.html', 'recomendaciones/directores/pagina/*/index.html', 'recomendaciones/musicos/pagina/*/index.html', 'recomendaciones/en-pantalla/pagina/*/index.html',
    'recomendaciones/parecidos/*/index.html',
    'recomendaciones/categorias/index.html',
    'recomendaciones/categorias/*/index.html',
    'recomendaciones/categorias/*/*/index.html',
    'recomendaciones/novedades.xml',
    'recomendaciones/novedades-de-la-semana/index.html',
    'recomendaciones/kindle/index.html', 'recomendaciones/peliculas/index.html', 'recomendaciones/musica/index.html',
    'recomendaciones/audiolibros/index.html', 'recomendaciones/audiolibros/*/index.html',
    'recomendaciones/proximos-lanzamientos.ics',
    'recomendaciones/llms.txt',
    'recomendaciones/llms/*.txt',
    'recomendaciones/ofertas.json',
    'recomendaciones/ofertas-estado.json',
    'recomendaciones/indice-catalogo.json', 'recomendaciones/indice-catalogo-vista.json', 'recomendaciones/indice-catalogo-resto.json', 'recomendaciones/indice-textos.json',
    'recomendaciones/indice-autores.json', 'recomendaciones/indice-autores-textos.json', 'recomendaciones/indice-editoriales.json', 'recomendaciones/indice-editoriales-textos.json', 'recomendaciones/indice-sagas.json', 'recomendaciones/indice-sagas-textos.json', 'recomendaciones/indice-traductores.json', 'recomendaciones/indice-traductores-textos.json', 'recomendaciones/indice-ilustradores.json', 'recomendaciones/indice-ilustradores-textos.json', 'recomendaciones/indice-narradores.json', 'recomendaciones/indice-narradores-textos.json', 'recomendaciones/indice-actores.json', 'recomendaciones/indice-actores-textos.json', 'recomendaciones/indice-directores.json', 'recomendaciones/indice-directores-textos.json', 'recomendaciones/indice-musicos.json', 'recomendaciones/indice-musicos-textos.json', 'recomendaciones/indice-pantalla.json', 'recomendaciones/indice-pantalla-textos.json',
    'recomendaciones/bot-books.json',
    'recomendaciones/menu.json',
    'recomendaciones/en-pantalla/index.html', 'recomendaciones/en-pantalla/*/index.html',
    'recomendaciones/proximos-lanzamientos/index.html', 'recomendaciones/proximos-lanzamientos/*/index.html',
    'recomendaciones/traductores/index.html', 'recomendaciones/traductores/*/index.html',
    'recomendaciones/ilustradores/index.html', 'recomendaciones/ilustradores/*/index.html',
    'recomendaciones/narradores/index.html', 'recomendaciones/narradores/*/index.html',
    'recomendaciones/actores/index.html', 'recomendaciones/actores/*/index.html',
    'recomendaciones/directores/index.html', 'recomendaciones/directores/*/index.html',
    'recomendaciones/musicos/index.html', 'recomendaciones/musicos/*/index.html',
    'recomendaciones/premios/index.html', 'recomendaciones/premios/*/index.html',
    'recomendaciones/libros/index.html', 'recomendaciones/parecidos/index.html',
    'recomendaciones/entrevistas/index.html', 'recomendaciones/entrevistas/*/index.html',
    'recomendaciones/bot-books/*.json',
    'editoriales/*/index.html',
    'editoriales-sitemap.xml',
    'editoriales/index.html',
    'editoriales/editoriales-data.json',
    'metodologia-editorial/index.html',
    'mapa-del-sitio/index.html',
    'sitemap.xml',
    'sitemap-*.xml',  # hijos del índice sitemap.xml
    'pagefind/**',
)

BOT_REF = re.compile(r'automation/reading-catalogue-[A-Za-z0-9-]+')


def git(*args: str) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout  # skipcq: BAN-B607 - git del PATH del runner


def cambiados(*span: str) -> list[str]:
    """Rutas del diff con -z y --no-renames (CI-027): un renombrado trae origen y destino."""
    return git_estado.nombres(ROOT, 'diff', '--name-only', *span)


def is_content(files: list[str]) -> bool:
    files = [f.replace('\\', '/') for f in files]
    # pagefind/*.js sale del binario fijado de pagefind; cambiarlo exige tocar scripts/ (vía completa).
    return bool(files) and all(allowed_path(f) and (f.startswith('pagefind/') or f in GENERATED_JS
                                                     or not f.endswith(EXECUTABLE)) for f in files)


def page_route(f: str) -> str | None:
    if not f.endswith('/index.html'):
        return None
    return '/' + f[: -len('index.html')]


def page_kind(route: str) -> str:
    parts = route.strip('/').split('/')
    return '/'.join(parts[:2]) if len(parts) > 2 else parts[0]


def sample_routes(files: list[str], size=lambda f: (ROOT / f).stat().st_size, limit: int = MAX_PAGES) -> list[str]:
    """Índices + las páginas cambiadas que siguen existiendo, de más a menos peso.

    Con más de `limit`, se toman por turnos de cada tipo de página (la más pesada de cada tipo primero), para que
    la muestra cubra todas las plantillas y sus casos más largos.
    """
    pages = []
    for f in files:
        route = page_route(f)
        if route and route not in HUBS:
            try:
                pages.append((size(f), route))
            except OSError:
                continue  # borrada: no hay nada que auditar
    pages.sort(key=lambda item: (-item[0], item[1]))
    routes = [route for _, route in pages]
    if len(routes) > limit:
        kinds: dict[str, list[str]] = {}
        for route in routes:
            kinds.setdefault(page_kind(route), []).append(route)
        queues = [list(v) for _, v in sorted(kinds.items())]
        picked: list[str] = []
        while len(picked) < limit:
            for queue in queues:
                if queue and len(picked) < limit:
                    picked.append(queue.pop(0))
        order = {route: i for i, route in enumerate(routes)}
        routes = sorted(picked, key=order.__getitem__)
    return [*HUBS, *routes]


def diff_range(event: str, base: str, head: str, ref: str) -> tuple[str, ...] | None:
    if event == 'pull_request' and base:
        return (f"{base}...{head or 'HEAD'}",)  # tres puntos: lo que aporta el PR, no lo que avanzó main
    if event == 'workflow_dispatch' and BOT_REF.fullmatch(ref or ''):
        return git('merge-base', 'origin/main', 'HEAD').strip(), 'HEAD'
    return None


def decide(event: str, base: str, head: str, ref: str) -> tuple[str, list[str], str]:
    try:
        span = diff_range(event, base, head, ref)
        if span is None:
            return 'full', [], f'evento {event or "desconocido"}: auditoría completa'
        files = cambiados(*span)
    except subprocess.CalledProcessError as exc:
        return 'full', [], f'no se pudo calcular el diff ({exc.returncode}): auditoría completa'
    if not is_content(files):
        others = [f for f in files if not is_content([f])]
        return 'full', [], 'hay cambios fuera del contenido generado: ' + ', '.join(others[:5]) + (' …' if len(others) > 5 else '')
    changed = sum(1 for f in files if page_route(f) and page_route(f) not in HUBS)
    routes = sample_routes(files)
    sampled = f' (muestra de {len(routes) - len(HUBS)} de {changed} páginas cambiadas)' if changed > MAX_PAGES else ''
    return 'content', routes, f'{len(files)} fichero(s) de contenido generado; se auditan {len(routes)} página(s){sampled}'


def main(argv: list[str]) -> int:
    if '--globs' in argv:
        print('\n'.join(CONTENT_GLOBS))
        return 0
    lane, routes, reason = decide(os.environ.get('EVENT_NAME', ''), os.environ.get('BASE_SHA', ''),
                                  os.environ.get('HEAD_SHA', ''), os.environ.get('HEAD_REF', ''))
    print(f'lane={lane} | {reason}')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as fh:
            fh.write(f'lane={lane}\nroutes={",".join(routes)}\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as fh:
            fh.write(f'### Vía de CI: {lane}\n{reason}\n' + ''.join(f'- `{r}`\n' for r in routes))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
