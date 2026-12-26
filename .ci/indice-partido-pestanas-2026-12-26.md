# Pestañas del catálogo: índice partido en vista + resto (26/12/2026)

Rama `perf/indice-catalogo-partido` (worktree `.worktrees/indice-partido`). Sigue a #3191 y a
`.ci/pestanas-primer-toque-medida-2026-12-26.md`. PR https://github.com/davidpd89/web-escritor/pull/3201, con «NO FUSIONAR» (la revisa David; sin auto-merge).

## 1. Medida de partida (web publicada + JS de main con #3191, que aún no estaba desplegado)

`qa/medir-pestanas-movil.mjs --js <main> --red 4g-lento`, Pixel 7, CPU 4x, 5 pasadas. Mediana:

| pestaña | vista pintada | red crítica | análisis JSON | tras la red |
|---|---|---|---|---|
| todos | 6091 | 5671 | 108 | 321 |
| próximos | 6468 | 6126 | 121 | 342 |
| novedades | 5383 | 2978 | 126 | 2405 |

Cronología de «todos» (DETALLE=1): índice 0,1→3,0 s (525 KB); JS hasta pedir las páginas ~2,5 s (decodificar, tarjetas,
mercado: un `renderMarket` de ~1,8 s con CPU 4x recorre los descuentos de las 26.000); /pagina/N/ 0,7 s; pintado.

Campos del índice que usa la primera pantalla de cada pestaña (sin filtros): `book-id`/`isbn` (identidad y su página),
`published`, `published-month`, `year` (estado y orden «Más recientes»), `no-cover` (fuera del listado) y, en
/kindle/ y /audiolibros/, `formats`. Solo al filtrar, ordenar o contar el panel: `group`, `categories`, `genero`, `rutas`,
`saga`, `pages`, `format-prices`, `format-discounts` (y el mayor descuento de «Solo con descuento»).
Tamaños (índice publicado, zstd 3): entero 532 KB; vista 158 KB; vista sin ISBN 29 KB; resto 371 KB.

## 2. Opciones

- **A (elegida): índice partido.** `indice-catalogo-vista.json` (lo de arriba) + `indice-catalogo-resto.json`, pedido
  detrás de las tarjetas. Mismo motor de filtros; sin depender del día.
- **B (descartada): primera página de cada pestaña ya hecha.** «Novedades» y «Próximos» dependen del día de Madrid que
  calcula el navegador: una página generada de madrugada daría tarjetas y recuentos de ayer hasta la siguiente carga;
  habría que repetir en Python orden, estado y recuento (riesgo de diferencias) para 4 pestañas × 3 rutas, y el primer
  filtro seguiría esperando los 532 KB enteros.
- **A sin ISBN (no hecha):** 29 KB en vez de 158 (≈0,65 s más en 4G lento), pero las tarjetas no tendrían `book-id` hasta
  el resto (mercado, páginas, validación de ids): mucho más código. Queda como siguiente paso posible.

## 3. Cambio

- `scripts/build-reading-catalogue.py`: `catalogue_index_files` escribe además vista y resto (la vista lleva `rest` con
  las columnas que faltan). `indice-catalogo.json` sigue igual para el JS viejo. Listas de generados: `.gitignore`,
  `materializar_generados.py`, `publish-reading-refresh.py`, `ci_content_lane.py`. El HTML no cambia.
- `assets/reading-catalogue.js`: hidrata con la vista (sin ella o si no se entiende, índice entero como antes); el resto
  se pide tras pintar (`addRest`, a trozos, olvida solo lo memorizado de esas columnas). Esperan al resto, con el aviso
  «Preparando la búsqueda…» de siempre: cualquier filtro salvo estado/texto/fechas/formato, los órdenes por páginas o
  precio y los recuentos del panel. El mayor descuento no se recalcula sin el resto. Si al llegar el resto ya se pidió otro
  estado, el panel se pinta antes con el de la pestaña (como con el índice entero: el orden de las casillas es el de la
  primera pintura, `data-base`). La dirección y el paso del historial se guardan al momento, también esperando.
- Versiones mezcladas: JS viejo + índice nuevo → lee `indice-catalogo.json` entero (sigue publicándose). JS nuevo + web
  vieja → la vista da 404 y lee el entero (probado contra la publicada). Vista o resto de otra versión → mismo `stale()`
  que el índice y los textos.
- QA que simulan «sin índice» bloquean también vista y resto (`reading-catalogue-browser.mjs`,
  `catalogue-mobile-filter-stress.mjs`, `medir-filtro-movil.py`, `scripts/medir-catalogo-movil.mjs`).
- Nuevo `qa/proxy-publicada.mjs`: la publicada en local con ficheros cambiados (`--partir` saca vista y resto del índice
  publicado). `medir-pestanas-movil.mjs`: el resto no cuenta como red crítica; `--device "Desktop Chrome"`; capturas con
  todas las fuentes cargadas y sin la guía. `primer-toque-paridad.mjs`: pasos «temprano» (género marcado antes del resto,
  CPU 4x y 4G lento) y «atrasTemprano» (categoría grande + Atrás antes del resto).

## 4. Antes / después (proxy local de la publicada, gzip en las dos; Pixel 7, CPU 4x, 5 pasadas, toque a 800 ms)

4G lento (RTT 150 ms, 1,6 Mbit/s). ms, mediana / máximo:

| pestaña | versión | vista pintada | panel (LISTO) | red crítica | JSON | tareas largas | KB críticos | KB tras el toque |
|---|---|---|---|---|---|---|---|---|
| todos | antes | 6095 / 7535 | 10698 / 16618 | 5728 | 108 | 2834 | 555 | 817 |
| todos | después | 3304 / 4394 | 11741 / 15810 | 3100 | 52 | 1841 | 220 | 815 |
| próximos | antes | 6178 / 8727 | 9906 / 12610 | 5821 | 123 | 3046 | 562 | 736 |
| próximos | después | 3163 / 3906 | 8940 / 11156 | 2970 | 39 | 1484 | 226 | 734 |
| novedades | antes | 4608 / 5666 | 9302 / 11800 | 2707 | 111 | 1712 | 477 | 478 |
| novedades | después | 2192 / 2712 | 10599 / 12641 | 1050 | 53 | 1270 | 142 | 476 |

4G (RTT 60 ms, 9 Mbit/s):

| pestaña | versión | vista pintada | panel (LISTO) | red crítica | JSON | tareas largas | KB críticos | KB tras el toque |
|---|---|---|---|---|---|---|---|---|
| todos | antes | 2904 / 4045 | 7878 / 9150 | 2711 | 114 | 1913 | 555 | 817 |
| todos | después | 2001 / 2807 | 7784 / 8969 | 1892 | 52 | 1442 | 220 | 815 |
| próximos | antes | 2781 / 2983 | 5214 / 5466 | 2637 | 93 | 1722 | 562 | 791 |
| próximos | después | 1548 / 1937 | 5270 / 5964 | 1416 | 40 | 996 | 226 | 734 |
| novedades | antes | 1866 / 2585 | 5566 / 7876 | 581 | 80 | 1097 | 477 | 478 |
| novedades | después | 1166 / 1670 | 7647 / 10866 | 296 | 53 | 714 | 142 | 476 |

Mejora de la vista pintada en 4G lento: 2,4-3,0 s (umbral pedido: 0,8 s). Bytes totales iguales (vista + resto ≈
entero). «Panel (LISTO)», los recuentos del Filtrar (cerrado en el móvil), son 5-6 s de CPU 4x en las dos versiones y
salen ruidosos: en una pasada con detalle de «novedades» en 4G, después 8,1 s frente a 8,7 s antes. Carga del PC (WMI)
16 % al empezar la tanda de 4G y 54 % al acabar. Las tablas son del JS de `6c600a6a01f`; lo añadido después
(`50f621a60e6`) solo toca la espera de un filtro, que estas medidas no recorren.

## 5. Comprobado

- Paridad (`qa/primer-toque-paridad.mjs`, base = JS de main, mismo HTML y datos por el proxy): toque, formato, búsqueda,
  buscar en filtro, temprano y atrasTemprano idénticos en `/recomendaciones/` (Pixel 7 y Desktop Chrome) y en
  `/recomendaciones/kindle/` (Pixel 7, sin «atrasTemprano», que se añadió después). Mientras espera, el nuevo enseña
  «Preparando la búsqueda en todo el catálogo…» (nunca un número) y la misma dirección que main.
- JS nuevo contra la web publicada (sin vista: 404) = JS de main: paridad OK (una primera pasada falló porque el catálogo
  publicado cambió de versión a mitad, 26.259 → 26.261 libros; repetida, OK).
- Capturas asentadas (3 por pestaña y versión, móvil y ordenador): cada captura del JS nuevo es idéntica píxel a píxel a
  alguna de main en las 3 pestañas × 2 dispositivos. Dentro de cada versión hay 2 variantes por la fuente del menú de
  secciones (`Newsreader` con `font-display: optional`: «Concursos» salta de línea según llegue; pasa también sin tocar
  el catálogo, 3 cargas: 96/136/136 px).
- Pruebas: `tests/test_catalogue_index.py` 11/11 (3 nuevas fallan con el generador y JS de main);
  `tests/test-catalogo-trozos.mjs` 12/12 (4 nuevas fallan con el JS de main; las 8 de antes pasan con los dos). De 11
  pasadas, 2 dieron 1 fallo suelto en la prueba de tiempos ya existente «ningún trozo pasa mucho de SLICE_MS» (hueco
  medido con el PC cargado justo tras cerrar el navegador o el rebase; `inSlices` no cambia); las demás, 12/12.
- Antes del push: las 4 de la norma 62/62; `test-public-artifact-contract.py` OK; `check-js-lint.py` no corre (sin
  eslint en local). `puerta_previa.py`: 486 contratos → los cubre Actions.

## Pendiente

- Veredicto de la CI de la PR (construye el catálogo entero: performance-budget-coverage, ci-content-lane, etc.).
- Tras desplegar: `QA_SOLO=pestanas node qa/recorrido-bugs-movil.mjs publicada` y medir la publicada sin proxy
  (`qa/medir-pestanas-movil.mjs`, zstd real).
- Posible siguiente paso: vista sin ISBN (29 KB, ≈0,65 s más en 4G lento) o recortar el JS de antes de pedir las
  páginas (~1-1,5 s con CPU 4x).
