# Primer toque en las pestañas de /recomendaciones/ (23/12/2026)

Tarea del jefe (23/12): el primer toque en el conmutador de vistas tardaba de 4 a 14 s en móvil. Filas
`revisar-17-12/2026-12-17-026-…` y `revisar-17-12/2026-12-18-jefe12-…-qa-recorrido-bugs-movil-mjs`.
Rama `perf/pestanas-primer-toque-2026-12-23` (worktree `.worktrees/pestanas-toque`, sparse sin `data/`).

## Causa medida (no era crear el DOM)

`reading-catalogue.js` ya creaba solo los `<li>` de la página visible. Perfil y marcas con Playwright (Pixel 7, CPU 4x) tras el
toque, sobre la página publicada:

- `apply()` tardaba ~1,1 s: `textMatch` normalizaba el texto de las 26.039 tarjetas para compararlo con `''` (sin búsqueda).
- `renderFacets()` era una sola tarea de 2-4,5 s (recorrido de 26.000 tarjetas + pintado de 1.582 casillas con un `sort`
  que leía `dataset` y hacía `querySelector` en cada comparación). Como las tarjetas de la vista «todos» esperan su HTML de
  `/pagina/N/`, esa tarea retrasaba también su pintado: «lista» = «facetas».
- `JSON.parse` del índice (4 MB) + `decodeIndex` + `cardsFromIndex` seguidos (~0,6-1,3 s en una tarea).
- `renderMarket()` tiraba la memo entera (`memo = new Map()`) en cada refresco (cada minuto y al volver a la pestaña) y
  calculaba el mayor descuento creando 26.000 listas.

## Cambios (sin cambio visual)

- `textMatch`: sin texto buscado casan todas sin mirar la tarjeta.
- Recuentos del panel en dos pasos: `facetTally` (recorrido) y `renderFacets` (pintado). Desde `apply` el recorrido va a
  trozos de 35 ms (`inSlices`, cede con `scheduler.yield`/`setTimeout`) y se abandona si llega otro estado. El resultado se
  guarda por estado (+ tarjetas, mercado y día): buscar dentro de un filtro o «Ver todas» solo repintan.
- Pintado del panel: casillas por faceta y su `<label>` en caché; la clave de orden se calcula una vez por casilla.
- Hidratación: se cede el hilo entre leer el JSON, deshacer columnas y crear tarjetas (estas, a trozos). La lectura del
  índice espera a que se levante el dedo y se pinte la respuesta del toque.
- El conmutador se marca en el mismo `pointerdown` (antes esperaba al `hashchange`).
- Memo por tarjeta (`card.memo`) que no se tira al refrescar precios; solo los formatos llevan la época del mercado.

## Mediciones (qa/medir-primer-toque.mjs, Pixel 7, CPU 4x, red real, A/B intercalado sobre la página publicada)

Mismo HTML y datos; solo cambia el script (`--js`). Medianas de 3 pasadas (la máquina estaba cargada: hay ruido).

| Toque | Versión | INP | conmutador marcado | lista (vista aplicada) | tarea larga máx | TBT |
|---|---|---|---|---|---|---|
| 1,5 s tras cargar | publicada | 160 ms | 216 ms | 5.881 ms | 2.917 ms | 4.900 ms |
| 1,5 s tras cargar | nueva | 184 ms | 83 ms | 5.029 ms | 315 ms | 1.219 ms |
| 4 s tras cargar | publicada | 264 ms | 320 ms | 4.969 ms | 2.623 ms | 4.355 ms |
| 4 s tras cargar | nueva | 224 ms | 139 ms | 4.039 ms | 278 ms | 1.039 ms |

Tanda anterior con la máquina más cargada (toque a 1,5 s, publicada 3 / nueva 4 pasadas): INP 416 → 540 ms, marcado
628 → 228 ms, lista 7,7 → 6,0 s, tarea larga 3,1 → 0,5 s, TBT 6,6 → 2,8 s.

Lectura honesta:
- INP < 300 ms en las medianas de la tanda final, en las dos versiones. El INP del toque depende sobre todo de la
  **espera de entrada** (lo que la página aún ejecuta al tocar: carga de `reading-catalogue.js` ~600 ms, `guia-web.js`,
  widgets); nuestro manejador son 40-70 ms y el pintado 80-130 ms. Hubo pasadas sueltas de 400-1.600 ms en las dos versiones
  cuando la máquina iba saturada.
- Lo que sí cambia de forma estable: el conmutador se ve marcado antes y, tras el toque, ya no hay tareas de 2-4 s
  (máx ~0,3 s): otro toque durante la hidratación responde.
- «Lista» sigue en 4-5 s: ~3 s son red (las dos páginas `/pagina/504/` y `/pagina/505/`, ~460 KB cada una, con el HTML de los
  próximos que abren la vista «todos»).

## Verificaciones

- `node --test tests/test-catalogo-trozos.mjs`: 6/6 (inSlices recorre en orden, cede entre trozos, ningún trozo pasa de
  ~SLICE_MS, se abandona si el estado cambia; `cardsFromIndex` a trozos = conversión de una vez; `textMatch` sin búsqueda no
  mira la tarjeta). El test destapó un fallo propio (trozos de mínimo 64 elementos) ya corregido.
- `qa/primer-toque-paridad.mjs` (publicada frente a nueva, misma página): idénticos recuento, tarjetas y orden, paginación,
  campos, chips, cascada y las 1.582 casillas (visible, desactivada, recuento, plegada, orden) tras el toque, tras marcar un
  formato, tras buscar «amor» y tras buscar dentro de un filtro. OK en `/recomendaciones/` y `/recomendaciones/kindle/`.
- Pytest obligatorio antes del push (4 ficheros): 54 passed.
- `puerta_previa.py --lista` elige más de 50 contratos: la cubre Actions. De los 47 que nombran el JS o recorren
  `qa/`/`tests/`: 210 passed; los 13 fallos y 16 errores locales son ficheros ausentes del checkout parcial (`data/`,
  páginas generadas), no del cambio.
- Lint JS local no disponible (sin `node_modules/eslint` en el worktree): lo cubre Actions.

## Pendiente

- Verificar en real tras desplegar: `node qa/medir-primer-toque.mjs --runs 5` y `qa/recorrido-bugs-movil.mjs`; cerrar
  entonces las dos filas con `scripts/pendientes_indice.py --estado <fila> x` (siguen abiertas, con nota).
- Siguiente paso de rendimiento: el `JSON.parse` del índice sigue siendo una tarea (~250-330 ms con CPU 4x); un Worker
  (`worker-src 'self'` lo permite) o trocear el índice lo quitaría. Y la carga inicial de `reading-catalogue.js` (~600 ms,
  sobre todo crear las 1.500 casillas de subgéneros) es la mayor espera de entrada si se toca muy pronto.
- Posible conflicto con #2823 (también toca el catálogo).
