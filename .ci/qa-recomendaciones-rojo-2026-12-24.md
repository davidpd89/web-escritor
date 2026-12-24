# Recommendations browser QA en rojo: carreras de lectura (24/12/2026)

Fila: `.ci/pendientes/actions/2026-12-23-qa-catalogo-7-rojos-de-recommendations-b.md`. Rama `jefe/qa-reco-carreras`.

## 1. Fallos de los últimos runs (paso «Validate reading catalogue and fixture interactions»)

| Run (rama, commit) | QA | Mensaje | ¿Se repite? / estado |
|---|---|---|---|
| 51505846741 (fix/panel-filtros-scroll-padding) | catalogue-facet-count-parity | `genero=ciencia-ficcion: el enlace no marca la opción` | No. Carrera de hash: arreglado en #2868 |
| 51497758538 (main, 47748851) | catalogue-user-profiles --only=tipo | `contemporanea-y-literaria: la casilla anuncia 1483 y salen 24.163 libros` | Intermitente (otros 7 tipos pasan). Carrera de clic: **esta PR** |
| 51497758538 | catalogue-user-profiles --only=perfiles | `tipo=edad-infantil-sin-indicar: casilla no visible` (escritorio y móvil) | No es carrera: slug renombrado a `edad-sin-indicar` (#2826). Ya arreglado en #2861 (valor sacado de la página) |
| 51469231375 (main, a4d9a05b) | catalogue-filter-matrix | `{"estado":"todos","grande":["poesia"]}: 3 etiquetas para 2 filtros` | No desde #2845 (etiqueta de grupo de la cascada) |
| 51469231375 | catalogue-ratings-trust | `sin JS: una nota a la vista` («5,0 (2 valoraciones)») | No desde #2845 (nota de Amazon D4) |
| 51469231375 | catalogue-user-profiles | rc=124 a 1200 s | No desde #2845 (dividido por secciones) |
| 51345059831 / 51311851360 (main, 23/12) | guia-web, reading-catalogue, intake, commerce, type-selector, novedades, user-profiles, static-pagination | QA viejos del rediseño D6 | Línea base de la fila; tratados en la rama del 23/12 noche y #2845 |

## 2. Cambios

- Nuevo `qa/lib/catalogo-listo.mjs` (no había helper común; ~15 QA tienen su propio `settle`):
  `catalogoListo` (catalogueReady + sin facetsPending/cataloguePainting/loading, dos fotogramas),
  `casillaAplicada` (casilla en el estado pedido + catálogo quieto) e `irAlCatalogo` (goto que, si solo cambia
  el hash, espera al hashchange antes de leer).
- `qa/catalogue-user-profiles.mjs`: `ready` usa `catalogoListo` (no miraba facetsPending); `open` espera al catálogo
  salvo en «estable» (allí st0 es el HTML estático a propósito); `box` espera a la casilla aplicada en vez de 500 ms.
- `qa/novedades-fechas-recorrido.mjs` (misma clase: goto a otro hash de la misma ruta + esperas fijas de 250-1200 ms):
  usa `irAlCatalogo`. No corre en este workflow.
- Barrido de `qa/*.mjs`: los demás goto con hash recargan (`reload`) o ya esperan al estado (facet-count-dependent,
  pagination-shareable-url, filter-parity, random-walk, interaction-matrix, sequence-fuzz). Fallos reales de la web: ninguno.

## 3. Comprobado

- `QA_ORIGIN=https://davidportodiaz.com node qa/catalogue-user-profiles.mjs --only=tipo`: FALLOS 0 (escritorio y móvil, 4 min).
- Tests rápidos de la norma: 54 passed. `python scripts/puerta_previa.py`: todo en verde.

## 4. Pendiente

- Run de `recommendations-browser-qa.yml` despachado sobre la rama (ver PR) y, tras fusionar, un run verde en main
  para borrar la fila. El seguimiento lo lleva el jefe.
- Unificar los `settle` locales de los demás QA con `qa/lib/catalogo-listo.mjs` (mecánico, sin fallo medido).
