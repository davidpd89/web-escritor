# Rendimiento en vivo de davidportodiaz.com (15/12/2026) — samuel56

Método: Lighthouse 13.6 móvil (preset por defecto, throttling simulado), Chromium de Playwright, user agent de Chrome de escritorio real (Cloudflare da 403 al de por defecto), 3 pasadas por URL, mediana por LCP. Script repetible: `python .ci/samuel56-rendimiento-vivo.py` (resultado en `%TEMP%/samuel56-lh`). Sin datos CrUX en `.ci/` (no hay ficheros con «crux»), así que **no hay contraste con campo**: todo es laboratorio.

## Tabla por página (comprobado)

| Página | URL | Perf | LCP (pasadas) | CLS | TBT | Total | JS | CSS | Pet. |
|---|---|---|---|---|---|---|---|---|---|
| portada | `/` | 41 | 7.0 s (5.8, 7.0, 7.2) | 0.000 | 2923 ms | 1762 KB | 68 KB | 87 KB | 55 |
| recomendaciones | `/recomendaciones/` | 60 | 7.6 s (7.1, 7.6, 7.6) | 0.000 | 164 ms | 932 KB | 76 KB | 91 KB | 53 |
| paginada | `/recomendaciones/pagina/2/` | 97 | 1.3 s | 0.009 | 254 ms | 1836 KB | 1258 KB | 90 KB | 46 |
| ficha, portada real | `/recomendaciones/libros/pintamos-9791388372087/` | 60 | 12.7 s (11.5, 12.7, 12.9) | 0.001 | 279 ms | 2123 KB | 1248 KB | 91 KB | 56 |
| ficha, portada provisional | `…/la-entonacion-declarativa-…-9788471339928/` | 88 | 1.3 s | 0.009 | 370 ms | 2132 KB | 1262 KB | 91 KB | 54 |
| ficha futura + saga | `…/la-desgracia-inevitable-carl-el-mazmorrero-7-9788410466784/` | 66 | 13.0 s (1.3, 13.0, 13.3) | 0.016 | 264 ms | 2177 KB | 1248 KB | 91 KB | 56 |
| autor grande | `/recomendaciones/autores/susaeta-ediciones/` | 86 | 1.1 s | 0.009 | 454 ms | 1930 KB | 1261 KB | 91 KB | 53 |
| sello grande | `/recomendaciones/editoriales/penguin-bolsillo/` | 90 | 1.4 s | 0.009 | 295 ms | 2001 KB | 1248 KB | 89 KB | 59 |
| género grande | `/recomendaciones/generos/narrativa/` | 87 | 1.6 s | 0.000 | 362 ms | 1995 KB | 1248 KB | 91 KB | 57 |
| buscador | `/recomendaciones/#q=dragon` | 41 | 16.3 s (16.0, 16.3, 18.6) | 0.060 | 4183 ms | 2818 KB | 76 KB | 91 KB | 76 |
| índice de autores (sustituye a «sagas», que no tiene página propia) | `/recomendaciones/autores/` | 89 | 1.7 s | 0.000 | 380 ms | 1829 KB | 1248 KB | 89 KB | 48 |
| texto | `/metodologia-editorial/` | 100 | 1.2 s | 0.000 | 0 ms | 573 KB | 33 KB | 72 KB | 31 |

Las sagas viven dentro de la ficha (`#orden-saga`); la futura+saga es la de Carl el Mazmorrero 7 (sale el 28/01/2027).

## Imagen LCP, fuentes, CSS/JS sin usar (comprobado)

- Ninguna imagen LCP lleva `loading=lazy` (audit `lcp-lazy-loaded` en las 12). Las portadas de cabecera sí llevan `fetchpriority=high`, `width`/`height` y `srcset` (verificado en HTML en vivo y en el audit de la ficha real). Ningún `unsized-images`.
- Sin recursos que bloqueen el renderizado ni fuentes bloqueantes (las fuentes van con `preload`).
- CSS sin usar: 10–15 KB por página del catálogo; JS sin usar: 0. No hay nada que arreglar ahí.
- CLS: máximo 0.060 en el buscador (`ul.catalogue-grid` se rellena por JS); en fichas y listados ≤ 0.016 (botón flotante de Telegram, bloque de formatos). Todo en verde salvo el buscador, que sigue < 0.1.

## Clases de fallo comunes

1. **`/assets/page-order.generated.js` (≈1,2 MB ya comprimido con brotli) en todas las plantillas de ficha/listado** (fichas, autores, sellos, géneros, índice de autores: 8 de 12 páginas, ~1,25 MB de JS frente a 33–76 KB en el resto). Solo sirve para pintar el pie «Anterior · Índice · Siguiente». Causa raíz: `scripts/build-page-order.py` mete **todas** las familias en un único `window.DP_PAGE_ORDER` y `buildSiblingPager()` (`assets/v1-editorial-interior-v4.js`, ~línea 309) lo carga entero aunque la página solo use su familia (y ni siquiera usa más que 2 vecinos). Carga con `async` tras `load`, así que no retrasa el LCP medido, pero sí gasta ~1,2 MB de datos móviles y ancho de banda compartido en cada visita. **Arreglo propuesto (no hecho):** partir el fichero por familia y, en la de libros, por tramos alfabéticos de ~500 ítems con el vecino de cada borde y el desplazamiento para el «N de total»; el JS elige el tramo por la ruta. Toca generador, JS (bump de versión), `ci_content_lane`, `materializar_generados` y sus pruebas: no lo hice por tamaño y por el choque de versión con #2302 (sube versión de assets).
2. **LCP de 7–13 s en simulación en las páginas con portada de otro origen** (portada, `/recomendaciones/`, ficha con portada real y futura; bimodal en la misma URL: 1,3 s / 13 s). Las portadas se sirven desde `davidpd89.github.io` (origen distinto), la cabecera no lleva `preconnect` a él y su caché es `max-age=600`. En una medición real con red 1,6 Mbps/150 ms y CPU ×4 (Playwright, `.ci/samuel56-lcp-trace.mjs`) la ficha real tuvo LCP 3,1 s y `/recomendaciones/` 0,8 s, de modo que el 12 s de Lighthouse simulado es en parte pesimismo del modelo. **Sin verificar** que `preconnect` lo arregle; hay que probarlo en una PR con medición antes/después.
3. **Cache-Control de los assets: `public, max-age=0, must-revalidate`** en HTML, CSS, JS, fuentes (`/assets/fonts/*.woff2`) y `/assets/*?v=hash`, con `CF-Cache-Status: HIT/MISS`. Las URL con `?v=` y las fuentes son inmutables y deberían llevar `max-age=31536000, immutable`; hoy cada visita repetida revalida todo. **No lo he tocado (Cloudflare/hosting); solo anotado.** No existe `_headers` en el repo.
4. **Portada (`/`)**: TBT 2,9 s y LCP 7 s. El peso (1,7 MB) lo dominan `hero-tinta-david-porto.mp4` (615 KB), `icon-512.png` (236 KB, también descargado en todas las páginas), fuentes y webp/avif. Hilo principal: `v1-shell.js` ≈1,1 s y evaluación del documento ≈1,3 s en CPU ×4. Fuera de mi alcance (visual/portada); queda como pendiente.
5. **Buscador**: descarga `/recomendaciones/indice-catalogo.json` (1,6 MB) y `reading-market.json` (202 KB), TBT 4,2 s, CLS 0.060, LCP 16 s. Solo 1 página afectada; pendiente de decisión (índice por trozos o carga bajo demanda al teclear).
6. `icon-512.png` (236 KB) y `reading-market.json` (202 KB) se descargan en fichas y listados aunque no se usen en pantalla (Lighthouse los cuenta como «Other»/«Fetch»): candidatos a revisar.

## Cambio de código

Ninguno. La clase 1 es la única con >2 páginas afectadas y causa raíz clara, pero el arreglo toca JS + generador + CI y choca con el bump de #2302; la 2 requiere medir antes de cambiar; la 3 es de Cloudflare. Esta PR solo lleva informe y scripts.

## Pendiente (no comprobado)

- No hay CrUX ni medición de campo.
- Lighthouse simulado no refleja el 3 s medido en Playwright en la ficha real: falta una medición con traza real (WebPageTest o `--throttling-method=devtools`) para fijar el LCP.
- Probar `preconnect` a `davidpd89.github.io` (clase 2) y trocear `page-order.generated.js` (clase 1).
- Pedir a quien gestione Cloudflare caché inmutable para `?v=` y fuentes (clase 3).

Archivos: `.ci/samuel56-rendimiento-vivo.py` (Lighthouse ×3 + mediana), `.ci/samuel56-lcp-trace.mjs` (entradas LCP con Playwright; `MSYS_NO_PATHCONV=1` en Git Bash).
Procesos: los Chromium de Lighthouse se cierran solos; no queda ninguno abierto (`tasklist` = 0 chrome).
