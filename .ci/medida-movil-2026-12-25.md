# Medida en móvil y arreglo del :has() del radar (25/12/2026)

Método: `node scripts/medir-movil.mjs` contra https://davidportodiaz.com. Chromium (Playwright) 390x844, DPR 3,
táctil, CPU x4 y red «Slow 4G» de Lighthouse (150 ms, 1,6 Mbps / 750 kbps) por CDP. Caché fría, una página
cada vez, 3 repeticiones, mediana. INP = la mayor duración de Event Timing (umbral 16 ms) de cada gesto; «—» = el
gesto no se pudo hacer o no existe en esa página. TBT = suma de (tarea larga − 50 ms) hasta 2,5 s después de `load`.

## Línea base (web publicada, antes del arreglo)

| Página | LCP ms | CLS | TBT ms | Tarea máx. ms | KB (doc/css/js/fuentes/img) | Alto px | Nodos | INP menú | INP filtros | INP buscador |
|---|---|---|---|---|---|---|---|---|---|---|
| portada | 1052 | 0 | 45 | 77 | 1314 (16/58/41/239/341 + vídeo 616) | 2644 | 580 | — | — | — |
| catálogo | 2060 | 0 | 416 | 285 | 605 (72/69/74/161/121 + fetch 106) | 23662 | 9555 | 208 | 304 | 64 |
| ficha | 2044 | 0 | 70 | 105 | 639 (11/69/82/161/207) | 4739 | 573 | 168 | — | — |
| autor (Stephen King) | 2956 | 0,008 | 59 | 92 | 423 (24/66/84/161/84) | 20548 | 1913 | 360 | — | — |
| editorial (Penguin Bolsillo) | 3704 | 0,008 | 128 | 117 | 558 (38/67/81/161/207) | 28796 | 2978 | 352 | — | — |
| categoría | 1956 | 0,008 | 69 | 110 | 685 (17/67/82/161/354) | 15695 | 994 | 160 | — | — |
| catálogo p. 2 | 2156 | 0,008 | 146 | 138 | 458 (37/68/84/161/104) | 23490 | 2650 | 232 | — | — |
| atlas | 2136 | 0 | 72 | 90 | 273 (23/66/22/158/1) | 13447 | 2064 | 288 | — | — |
| concursos | 2068 | 0 | **683** | **500** | 296 (66/46/23/158/0) | 49329 | 5987 | 296 | — | — |

Gestos sin dato fiable: «marcar categoría», «ordenar» y «pasar página» del catálogo (el selector del script no
acertó o el gesto quedó por debajo de 16 ms); en la portada, el menú es otro botón. Quedan para afinar el script.

## Causas analizadas (trazas CDP con CPU x4)

1. **Concursos: `html:has(main#contenido [data-radar-grid])` en 120 selectores** (`radar-convocatorias.css`).
   Cada escritura del DOM (filtros, reloj, analítica, contadores) recalculaba el estilo de todo el documento:
   **128 ms por escritura; 0,6 ms al quitar esas reglas**. Es la causa elegida: se quita sin tocar el aspecto.
2. Abrir el menú (160–360 ms en todas las páginas): unos 150 ms son propios de `showModal()` (deja inerte el
   documento entero y recalcula todo). Quitar el bloqueo de scroll (`html:has(dialog:modal)`) no cambia nada que
   supere el ruido. Para quitarlo habría que cambiar cómo se comporta el menú. No se toca.
3. Editorial/autor, LCP de 3,0–3,7 s: la primera maquetación tarda unos 950 + 310 ms antes del primer pintado. No
   depende de las tarjetas (ya llevan `content-visibility:auto`): pasa en todas las páginas (`/accesibilidad/`:
   786 ms) y baja a la mitad con una sola fuente. El coste es tipográfico, así que se queda fuera por diseño.
4. Radar JS: `toLocaleDateString` por ficha caducada cuesta 98 ms en 159 fichas, y `explain()` reescribe todas las
   notas, otros 39 ms. Queda pendiente: es menor que la causa 1.

## Arreglo y medida antes/después (concursos, mismo método)

El `<html>` lleva `data-radar-page` (lo escribe `scripts/build-radar-opportunities.py`) y las 120 reglas cuelgan
de ese atributo. Antes y después se midieron con `--parche` (la misma sustitución, pero en vacío para el «antes»), así
que el HTML y el CSS llegan igual en las dos tandas.

| concursos | LCP ms | TBT ms | Tareas largas | Tarea máx. ms | INP menú | INP buscador |
|---|---|---|---|---|---|---|
| antes | 2184 | 505 | 3 | 343 | 344 | 144 |
| después | 2264 | **190** | **1** | 240 | **240** | **64** |

Presupuesto: `tests/test_css_has_raiz.py`. `radar-convocatorias.css` no puede volver a tener un `:has()` con sujeto
html/body, y se pone un trinquete de 542 para el resto del CSS (editoriales.css 121, noveris.css 112,
v1-identity.css 105, clubes-samuel.css 101, herramientas-index.css 70…).

## Verificaciones

- Comprobado: `tests/test_css_has_raiz.py` (4), `test_radar_caducadas_dia.py`, `test-radar-builder-parity-v1`,
  `test-professional-builders-idempotent`, `test-radar-empty-interaction-contract`,
  `test-radar-html-no-trailing-whitespace`, `test-radar-card-eligibility-fields`, `test-radar-dates.mjs` y los 4
  de «antes de cada push», todos en verde. El generador reproduce el `index.html` subido (solo cambia la etiqueta
  `<html>`).
- `puerta_previa.py`: fallan 6 contratos que necesitan el árbol publicado materializado (sitemap.xml,
  `materializar_generados.py --asegurar`), algo prohibido en local. Los cubre Actions.
- Main tenía en rojo «Contratos en main tras fusionar» (run 51701854465). Sus tests (`test_public_time_semantics_codex_p2`,
  `test-public-time-event-chronology`, `test_reading_sheet_import_smoke`) pasan en la cabeza de main rebasada.
- Pendiente: verlo publicado en producción (repetir `--solo concursos` sin parche cuando se despliegue).

## Pendientes

- Los mismos `:has()` con sujeto `<html>` en editoriales.css, noveris.css, v1-identity.css, clubes-samuel.css y
  herramientas-index.css (una PR por hoja, midiendo antes/después con `medir-movil.mjs --parche`).
- Catálogo: TBT 416 ms e INP de abrir filtros 304 ms (9.555 nodos). Afinar en el script los gestos sin dato.
- Radar JS: un solo `Intl.DateTimeFormat` y no reescribir notas sin cambios.
