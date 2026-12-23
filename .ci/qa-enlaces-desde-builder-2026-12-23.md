# QA: enlaces de menú desde la fuente del builder (23/12/2026)

Origen: PENDIENTES / ACTIONS 22/12. #2676 quitó «Géneros» del menú y el QA lo seguía esperando con una copia a mano (humo rojo en #2686 y #2687).

## Estado encontrado
- `qa/reading-catalogue-browser.mjs` ya estaba corregido en main por #2712 (compara con el menú del HTML servido).
- `qa/reading-commerce-browser.mjs` seguía con `['Catálogo de libros', 'Géneros', 'Autores', 'Editoriales', 'Atlas literario']` para el panel «Busco libros para leer» de la portada; `data/navigation.json` ya no trae «Géneros» (y sí «Novedades y próximos»), así que esa comprobación fallaría.

## Cambios
- `qa/reading-commerce-browser.mjs`: las entradas esperadas salen de `data/navigation.json` → `caminos[reader].grupos[0].enlaces` (la misma fuente con la que `scripts/build-site-shell.py` pinta `#masthead-submenu-reader`).
- `tests/test_qa_menu_sin_listas_literales.py` (contrato): falla si algún `qa/**/*.mjs` tiene un array solo de textos con ≥3 etiquetas de menú (de `caminos` y `menu` de navigation.json), o ≥2 si una es «Géneros». Incluye autocomprobación con la copia de #2676.
- Sin cambios visuales ni en builders/workflows.

## Verificado
- Contrato nuevo: 3 en verde; con la versión anterior de reading-commerce-browser.mjs detecta la lista.
- `node --check` del QA tocado; tests previos al push (54 ok); `scripts/puerta_previa.py`: todo en verde.

## Pendiente
- `qa/reading-commerce-browser.mjs` no se ha ejecutado en navegador en local (necesita servidor y Playwright): lo cubre la CI de la PR.
- Falsos negativos posibles: listas de URL de menú (no etiquetas) no entran en el contrato; las encontradas (`recorrido-movil-tactil`, `rendimiento-lector-movil`) son páginas a recorrer, no menús.
