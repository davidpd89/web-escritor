# Informe: cinco tests de navegador restantes tras el catálogo nuevo — 12/12/2026

## CI de #2136
Fusionada en main (3c5aaafc, 12/12 05:25 UTC), por tanto con lo obligatorio en verde. Los checks no obligatorios seguían pendientes al consultarlo.

## Causa por test (reproducido en local, Edge temporal, servidor propio en 4391)
| Test | Veredicto | Causa |
|---|---|---|
| catalogue-sequence-fuzz | test desfasado | #2135: «página X de Y» ya no va en el recuento (`N libros`); está en `.catalogue-pagination__position` (sr-only). El test leía pages=1 siempre. |
| catalogue-filter-interaction-matrix | test desfasado | #2121: el buscador ignora puntos, espacios, guiones y apóstrofos; el modelo del test usaba `includes` simple (1733 vs 1894). |
| catalogue-filter-parity | test desfasado | (1) «Descuento» es casilla con value «1»: el test leía el value aunque no estuviera marcada (22252 vs 14340). (2) mismo modelo de búsqueda que arriba. `edad` ya no tiene casillas: el bucle por FACETS no falla. |
| reading-novedades-browser | bug de la web + test | Enlaces de vista de 34 px → 44 px; a 320 px la barra se recortaba (scroll) → salta de línea; el test no sabía ordenar con el panel/hoja móvil (nuevo `setOrden`). |
| guia-web-browser | test desfasado (+ pendiente de la web) | `[data-filter="precio_formato"]` es ahora un select oculto: el paso «Precio y formato» se salta. En móvil, «Encuentra un sello» (editoriales) queda en el cajón «Filtrar». |

## PR
- A: tests desfasados (fuzz, interaction, parity + reference, guía) + lección.
- B: web: área táctil y salto de línea de las vistas (`reading-catalogue.css` v80, hash, `setOrden`, novedades).

## Comprobado (local)
PASS: catalogue-sequence-fuzz (4×14), catalogue-filter-interaction-matrix, catalogue-filter-parity (170 consultas, `QA_PARITY_MIN_RANDOM=50`), guia-web-browser (todas las zonas), reading-novedades-browser. `tests/test_lecciones.py` OK.
`check-asset-versions.py` solo falla por mis páginas generadas locales viejas (no en git).

## Pendiente
- CI de las dos PR (auto-merge activado; sin comprobar al escribir esto).
- Guía: apuntar el paso de precio a la sección «Precio (€)» (`[data-panel-section="precio"]`), el de editoriales en móvil al botón «Filtrar», y quitar «edad» de los textos. Exige subir `guia-web.js` y `v1-shell.js` (95 páginas): se hará aparte.
- Un fuzz con más secuencias (`FUZZ_RUNS` por defecto 12) no se ha corrido entero en local.
