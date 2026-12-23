# Paginar fichas de autor y sello + simulador que mide el índice (23/12/2026)

Rama `paginar-autores-sellos` (worktree `.worktrees/paginar-autores-sellos`). PR: ver la salida del trabajador
(se creó lista y con auto-merge squash). Fila: `.ci/pendientes/actions/2026-12-23-catalogo-a-1000-5000-rojo-desde-el-21-12.md`.

## Problema medido

Workflow «Catálogo de lectura a +1000 y +5000 libros» rojo a diario desde el 21/12
(https://github.com/davidpd89/web-escritor/actions/runs/51325205626). Ya con +0:
- `pagina_editorial_kb = 1994 > 600`: `recomendaciones/autores/varios-autores-c29b9f46/` sin paginar (crece con el catálogo).
- `hidratacion_gzip_mb = 17.6 > 12`: sumaba todas las `/recomendaciones/pagina/N/`, que el cliente ya no descarga
  (`assets/reading-catalogue.js` filtra con `recomendaciones/indice-catalogo.json`).

## Cambios

- `scripts/build-reading-catalogue.py`: las fichas de autor se paginan de `CATALOGUE_PAGE_SIZE` (96) como las de sello
  (que ya lo estaban en main): `/recomendaciones/autores/<slug>/pagina/N/`, canonical propio, mismo `catalogue_pager`
  (rel prev/next, nav accesible) y misma tarjeta; la página 1 no cambia de URL y conserva lo editorial. Continuaciones en
  el registro (sitemap por canonical, `searchIndex: false` en Pagefind, como las de sello), en el mapa del sitio
  (crece por páginas, no por libros: hoy 4 autores con >96 libros, 7 páginas nuevas), huérfanas y JSON-LD
  (`Person` común con `@id` de la página 1).
- `scripts/reading_quarantine.py`, `scripts/refresh-reading-catalogue.py`: retiran continuaciones de autor sobrantes.
- `scripts/publish-reading-refresh.py`: admite `recomendaciones/autores/<slug>/pagina/N/index.html`.
- `scripts/check-wikidata-sameas.py`: el QID de autor vale también en sus continuaciones.
- `qa/feeds-sitemap-jsonld.py`: las continuaciones de autor entran en la muestra de JSON-LD (antes en ninguna).
- `qa/reading-growth-simulation.py`: `pagina_editorial_kb` mide la mayor ficha de autor o sello ya paginada;
  `hidratacion_gzip_mb` → `indice_gzip_mb` (presupuesto 3,0 MB, medida documentada en `INDICE_MEDIDO_23_12`).
- `tests/test_reading_author_pages.py`: paginación con libros sintéticos (2×96+8), canonical, pager, JSON-LD, mapa,
  cuarentena, publicador, Wikidata y el simulador midiendo el índice.

No se tocan workflows. `ci_content_lane.CONTENT_GLOBS` no se amplía (debe coincidir con los `paths` de los workflows y el
HTML ya no se versiona, ADR 0002).

## Verificado en local

- `python qa/reading-growth-simulation.py --extra 0`: `{"libros": 26039, "paginas_hub": 543, "primera_pagina_kb": 436,
  "indice_mb": 3.83, "indice_gzip_mb": 1.29, "paginas_editoriales": 5079, "pagina_editorial_kb": 380,
  "pagina_editorial_mayor": "recomendaciones/editoriales/colex/index.html"}`; fichas de autor: 4050 autores → 4066 páginas.
  `build_s` = 4270 s solo por la máquina saturada (CI: ~300 s); no es un dato del cambio.
- Índice a +5000 (script ligero, mismo `catalogue_index`, cuadra con +0): 30 689 libros, 4,51 MB, 1,42 MB gzip.
- La vuelta +5000 completa se paró (más de 1 h en local): la mide el workflow.
- Tests: `tests/test_reading_author_pages.py` (13), batería «antes de cada push», `test_carga_escribe_solo_lo_publicable`,
  `test_check_wikidata_sameas_authors`, `test_qa_feeds_sitemap_jsonld`, `test_workflow_dependencias_python`: verdes.
- `tests/test_reading_publisher_pages.py`: 7 fallan en local solo por no tener el HTML materializado
  (`recomendaciones/index.html` no existe en el worktree); lo cubre Actions.
- `puerta_previa.py --lista`: 348 contratos (>50) → delegada a Actions.

## Pendiente

- CI de la PR y, tras fusionar, el workflow de crecimiento en main en verde (+1000 y +5000). Con eso, cerrar la fila [x].
- Aprovechado: commit local previo sin empujar del worktree `.worktrees/pag-autores-sellos` (rama
  `fix/paginar-autores-sellos`, 16:11); ese worktree queda abandonado y se puede borrar.
