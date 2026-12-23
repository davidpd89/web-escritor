# Rendimiento en móvil (Core Web Vitals), davidportodiaz.com, 23/12/2026

Rama `perf/rendimiento-movil-2026-12-23`. Tarea: medir en móvil 13 páginas, arreglar lo que no cambie el aspecto y
dejar la tabla de antes y después.

## Método (comprobado)

- **No hubo PageSpeed Insights**: la cuota anónima diaria del proyecto compartido estaba agotada (429). Ni `.env`,
  ni `.env.local`, ni las variables de usuario tienen clave de PSI o de CrUX, y la única clave de Google en local
  (Gemini) da 403 en PSI y en CrUX. `CRUX_API_KEY` solo existe como secreto de GitHub.
- Por eso medí con **Lighthouse 13.6 en local**, que es el motor de PSI con la misma configuración móvil (Moto G
  simulado, 4G lenta, CPU x4), con dos pasadas por URL y la mediana por LCP. Script nuevo y repetible:
  `python scripts/psi_movil.py` (usa la API de PSI si hay `PSI_API_KEY`/`CRUX_API_KEY` y, si no, Lighthouse local).
- **El equipo estaba muy cargado** (otros trabajadores a la vez): el `benchmarkIndex` iba de 3 a 1500. El script
  repite la pasada si baja de 800, pero aun así **el TBT y el LCP de algunas páginas no son fiables** (te-lo-digo:
  TBT de 22 s con LCP de 6,1 s o 15,6 s en pasadas casi seguidas). Lo que sí es estable: los bytes, el nodo LCP, el
  CLS y los reflows forzados.
- Fichas y autores elegidos por clics en Search Console (artefacto `gsc-rendimiento` del run 50806640564, del 22/11
  al 19/12). `valores-en-el-tiempo-2026…` (103 clics) y `arte-en-aragon…` (63) **dan 404 hoy**, así que entró la
  siguiente con 200 (`la-bola-negra…`). Puede interesar revisar esas dos 404, que tienen tráfico.

## Datos de campo (CrUX, p75 de 28 días, del mismo artefacto)

| Origen | LCP | INP | CLS | FCP | TTFB |
|---|---|---|---|---|---|
| móvil | 1,49 s | 103 ms | 0,00 | 1,43 s | 624 ms |
| escritorio | 1,19 s | 51 ms | 0,00 | 1,18 s | 511 ms |

Todo en «bueno». CrUX no da datos por URL de ninguna página (`sin_datos`: no llegan al umbral de tráfico).

## Antes (Lighthouse 13.6 local, móvil, mediana de 2 pasadas)

| Página | Perf | LCP s (pasadas) | CLS | TBT ms | Peso KB (JS/img/fuentes) | Pet. | CPU | Nodo LCP |
|---|---|---|---|---|---|---|---|---|
| `/` | 52 | 2.9 (1.9, 2.9) | 0.000 | 8707* | 1498 (65/187/278) | 53 | 832 | vídeo de la intro |
| `/recomendaciones/` | 51 | 6.5 (6.3, 6.5) | 0.000 | 3136 | 813 (91/88/200) | 55 | 1154 | 2.ª portada de la rejilla |
| `/recomendaciones/autores/` | 92 | 1.5 (1.5, 1.5) | 0.000 | 472 | 706 (114/16/200) | 49 | 1355 | texto de la cabecera |
| `/recomendaciones/editoriales/` | 25 | 11.0 (3.2, 11.0)* | 0.014 | 7233* | 1174 (102/140/200) | 55 | 1314 | texto de la cabecera |
| ficha todo-bajo-control | 97 | 1.7 (1.5, 1.7) | 0.000 | 120 | 858 (114/161/200) | 56 | 1046 | texto de formatos |
| ficha la-abadia-sin-ojos | 74 | 1.6 (1.3, 1.6) | 0.000 | 703 | 867 (114/170/200) | 56 | 1340 | texto de formatos |
| ficha reset | 50 | 5.1 (3.9, 5.1)* | 0.000 | 5830* | 822 (117/122/200) | 56 | 1047 | texto de formatos |
| ficha la-bola-negra | 63 | 2.3 (2.3) | 0.000 | 6435* | 805 (114/108/200) | 56 | 1213 | h1 |
| ficha te-lo-digo | 25 | 15.6 (6.1, 15.6)* | 0.000 | 22250* | 829 (116/129/200) | 56 | 1398 | h1 |
| autor brian-weiss | 96 | 1.7 (1.3, 1.7) | 0.009 | 89 | 743 (115/74/200) | 50 | 1514 | texto de la cabecera |
| autor pedro-feijoo | 97 | 1.3 (1.3, 1.3) | 0.009 | 76 | 759 (116/93/200) | 50 | 1182 | texto de la cabecera |
| `/herramientas/` | 87 | 0.9 (0.9) | 0.000 | 527 | 606 (63/8/216) | 41 | 1304 | h1 |
| `/herramientas/que-tipo-de-lector-eres/` | 21 | 10.4 (0.9, 10.4)* | **0.162** | 14748* | 588 (51/0/216) | 38 | 1298 | entradilla |

`*` = cifra contaminada por la carga del equipo (TBT de varios segundos en páginas que, con la CPU libre, dan entre 100
y 700 ms). La cifra estable de esa página es el CLS 0,162 (igual en las dos pasadas).

Oportunidades principales que repiten en casi todas: trabajo del hilo principal (`reading-catalogue.js` en fichas y
listados, `script.js`/`v1-shell.js`, y en la portada los scripts en línea), **20 CSS que bloquean el renderizado**
(ahorro estimado de 250 a 800 ms), JS sin minificar (unos 24 KB), CSS sin usar (de 14 a 20 KB), caché `max-age=0`
y la **fuente Newsreader de 129 KB** en todas las páginas.

## Arreglado en esta PR (sin cambio visible)

| Qué | Antes | Después (comprobado en local) | Cómo se comprobó |
|---|---|---|---|
| Newsreader (`nr-normal-400-600-latin(-ext).woff2`): el eje `wght` iba de 200 a 800 y el CSS solo declara de 400 a 600; recortado a 400–600 con `fontTools.varLib.instancer` (`opsz` intacto) | 132 000 + 86 608 B | 92 184 + 59 252 B (**−40 KB en cada página**; −67 KB con latin-ext) | Contornos a 400/450/500/550/600 × opsz 6–72: diferencia máxima 1,9 unidades de 2000 (redondeo). Render en Chromium: anchura de línea con una diferencia máxima del 0,03 % (0,4 px en una línea de 3220 px); muestra visual idéntica |
| Carrusel de relacionados en fichas (`assets/reading-catalogue.js`): `update()` se llamaba al cargar además de con el `ResizeObserver` y forzaba un layout síncrono de toda la ficha | reflow forzado de 360 ms (Lighthouse, ficha de la abadía) | sin la llamada: el `ResizeObserver` hace lo mismo tras el primer layout y antes de pintar (sin RO, se conserva la llamada) | revisión de código: los controles empiezan `hidden` en el HTML y el resultado es el mismo en el mismo fotograma. **Sin medición después** (la ficha no está en el checkout parcial) |
| Test «¿Qué tipo de lector eres?»: las 6 preguntas las pintaba el JS sobre un `div` vacío y todo lo de debajo saltaba | CLS 0,162 en producción (2 de 2 pasadas) | preguntas ya en el HTML, con el mismo marcado que genera el JS; el JS solo las pinta si faltan. CLS local 0,028 → 0,000 con JS retrasado 1,5 s | `qa/tipo-lector-browser.mjs` PASS; `tests/test-tipo-lector.mjs` OK, con una comprobación nueva: las preguntas estáticas deben coincidir con `QUESTIONS` del motor. Además, el `<noscript>` ya decía «puedes leer las preguntas» y ahora es verdad |

Script nuevo: `scripts/psi_movil.py` (PSI o Lighthouse local, filtro por CPU, tabla en Markdown, `resumen.json`).

## Después

**Pendiente**: no se volvió a medir tras el despliegue porque la tarea termina sin esperar a la CI. Hay una fila en
`.ci/pendientes/rendimiento-movil/2026-12-23-re-medir-movil-tras-desplegar-perf-rendi.md` con las cifras de antes.
Lo que hay que esperar: fuentes de 200–216 KB a unos 160–176 KB por página, CLS de 0,162 a 0 en el test, y sin el
reflow de 360 ms en las fichas con relacionados. Comando: `python scripts/psi_movil.py --salida %TEMP%/psi-despues`
(con la CPU libre o con una clave de PSI).

## Para David (cambian el aspecto o la arquitectura: no se ha hecho nada)

1. **Portada**: el vídeo de la intro (`hero-tinta-david-porto.mp4`, 616 KB) es el LCP en la primera visita y lo
   que más pesa en móvil. Un póster estático en móvil o `preload="none"` cambiaría lo que se ve.
2. **20 hojas CSS que bloquean el renderizado** (11 `<link>` y 9 `@import` en `v1-shell.css`) en fichas y listados:
   juntarlas en un paquete por plantilla ahorraría unos 250–800 ms de FCP/LCP de laboratorio. No cambia el aspecto,
   pero toca todos los generadores y miles de HTML: es una tarea propia.
3. **Minificar JS/CSS en el despliegue** (unos 24 KB de JS y 6–17 KB de CSS por página según Lighthouse).
4. **Caché**: HTML, CSS, JS (`?v=huella`) y fuentes salen con `public, max-age=0, must-revalidate` (GitHub Pages
   detrás de Cloudflare, sin `_headers`). Una regla de Cloudflare para servir `?v=` y `/assets/fonts/` con
   `max-age=31536000, immutable` necesita acceso a Cloudflare.
5. `icon-512.png` (237 KB) se descarga en todas las páginas por el manifest. Un icono de 192 px en el manifest lo
   evitaría en Chrome, pero el contrato PWA obliga a meter todo icono del manifest en el `APP_SHELL` del service
   worker, que ya precachea el de 512: para el usuario real no ahorra nada sin tocar el SW. Descartado de momento.
6. **Clave de PSI/CrUX en local**: con `PSI_API_KEY` en `.env.local` el script usa la API y las cifras dejan de
   depender de la carga del equipo.
7. Dos fichas con tráfico dan 404: `valores-en-el-tiempo-2026-sellos-de-espana-y-andorra-9788488841674` y
   `arte-en-aragon-9788476101759`.

## Verificaciones

- `node tests/test-tipo-lector.mjs` OK; `node qa/tipo-lector-browser.mjs` PASS.
- Tests previos al push (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`): 54 passed.
- `puerta_previa.py --lista` elige 192 contratos (más de 50): **los cubre Actions**, no se corrieron en local.
- El candado de huellas (`asset-version-hashes.json`) ya no se exige (ADR 0006, fase 2): no hace falta subir `?v=`.

## Procesos

Los Chromium de Lighthouse y Playwright se cerraron al terminar cada pasada. El junction `node_modules` del worktree
(hacia el del checkout principal) se quitó al acabar.
