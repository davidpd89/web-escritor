# r1: «Catalogue failure resilience (advisory)» vuelve a verde (18/12/2026)

## Problema
Runs en main: 50152890396 (21:46Z, ya con #2425), 50150494898 y 50138826450 (este, por otra causa: `fill` sobre el campo de precio plegado, ya arreglada en #2425).
`qa/reading-failure-resilience-browser.mjs` fallaba en los 12 casos (390 y 1280 px, todos los modos con mercado):
`Price filtering excludes editions above the limit` (esperaba 0 libros con «Hasta 0,01 €» y salía el libro).

## Causa (bug real, no test frágil)
#2357 hizo que un número fuera del `min/max` del campo no filtre (`outOfRange` con `validity.rangeUnderflow/Overflow`).
Pero `min/max` de `precio_min`/`precio_max` son dinámicos: `renderFacets` los fija al rango de precios de los resultados actuales
(p. ej. un solo libro de 37,95 € → min=37, max=38). Con ese rango, «Hasta 5 €» quedaba «por debajo del mínimo» y se **ignoraba**:
el lector veía todos los libros en vez de 0. Lo mismo con «Desde» por encima del máximo.

## Cambios
- `assets/reading-catalogue.js`: `outOfRange` usa solo los límites absolutos del campo (`NUMBER_LIMITS` 0–100000), no el `min/max` dinámico. Negativos y absurdos siguen sin filtrar (`#precio_min=-5` etc. de `qa/catalogo-filtros-orden-recorrido.mjs`).
- `tests/test_catalogo_filtros_foco_rango.py`: el contrato exige `NUMBER_LIMITS` y prohíbe `rangeUnderflow/Overflow` en `outOfRange`; test nuevo que detecta el código anterior.
- `qa/reading-failure-resilience-browser.mjs`: tras «Restablecer» a 390 px se cierra el cajón modal de filtros («Aplicar filtros») antes de pulsar «Siguiente»; con el cajón abierto interceptaba el clic (fallo tapado hasta ahora por el del precio).

## Verificado (local, worktree ligero, sitio generado con build-reading-catalogue.py)
- Antes: 12/12 casos con mercado en rojo (reproducido igual que en CI). Después: `node qa/reading-failure-resilience-browser.mjs` 12/12 PASS (390 y 1280, 6 modos).
- pytest: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_git_rutas_nul, test_catalogo_filtros_foco_rango: 57 passed.

## Pendiente / no comprobado
- `puerta_previa.py` lista 152 contratos (>50): no se ejecuta en local, la cubre Actions. check-runtime-scoping / check-asset-versions tardan >5 min en el árbol ligero: tampoco corridos.
- Otras QA de filtros de precio (catalogo-filtros-orden-recorrido, catalogue-filter-matrix) no corridas en local: las cubre CI.
- Confirmar verde de «Catalogue failure resilience (advisory)» en main tras fusionar (lo vigila el jefe).
