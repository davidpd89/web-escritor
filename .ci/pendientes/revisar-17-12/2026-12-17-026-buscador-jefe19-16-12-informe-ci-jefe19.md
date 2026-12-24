---
estado: "[ ]"
prioridad: "normal"
tarea: "Buscador (jefe19 16/12, informe .ci/jefe19-buscador-indice-2026-12-16.md): LCP en frío ya…"
pr: ""
---
Buscador (jefe19 16/12, informe .ci/jefe19-buscador-indice-2026-12-16.md): LCP en frío ya OK (3,6 s; el índice no se pide en frío). Queda la PRIMERA BÚSQUEDA: ~8-12 s de hilo bloqueado (CPU x4) por crear 26.125 tarjetas en el DOM + normalizar. Causa: el diseño (una tarjeta DOM por libro). Arreglo real = no crear DOM de las ocultas (refactor de reading-catalogue.js); cambiar setAttribute por HTML NO ayuda (medido).
  - 23/12: SIGUE. qa/recorrido-bugs-movil.mjs en vivo: las pestañas tardan entre 4 y 14 s en el primer toque (Pixel 7 e iPhone 13). Hace falta refactorizar reading-catalogue.js (más de 1 h)
  - 23/12 pestanas-toque (rama perf/pestanas-primer-toque-2026-12-23): tras el toque el trabajo va a trozos (recuentos del panel, filas del índice), sin normalizar 26.000 tarjetas con búsqueda vacía y el conmutador se marca en el mismo frame. Pixel 7 CPU 4x, medianas: tarea larga máx 2,9 s → 0,32 s, TBT 4,9 s → 1,2 s, INP 160-264 → 184-224 ms, lista 5,9 → 5,0 s (≈3 s son red de /pagina/N/). Paridad visible OK. Falta: verificar en real tras desplegar (qa/medir-primer-toque.mjs) y el JSON.parse del índice (~300 ms, una tarea). Informe .ci/pestanas-primer-toque-2026-12-23.md
  - 24/12 pestañas verificadas en producción (marcada 78 ms, tarea larga 276 ms). Queda medir la PRIMERA BÚSQUEDA escrita en real; si sigue >1 s de hilo bloqueado, refactor de reading-catalogue.js.
  - 24/12 conciliación: SIGUE. Pestañas resueltas (#2828, verificadas en producción); índice más ligero (#2744). Falta medir en real la PRIMERA BÚSQUEDA escrita (no hay medidor en qa/ para eso); si pasa de 1 s de hilo bloqueado, refactor de reading-catalogue.js
  - 24/12 05:00 primera búsqueda MEDIDA (qa/medir-primera-busqueda.mjs, Pixel 7 CPU 4x, «dragon»): publicado INP 1208-1584 ms, tarea larga 1095-1411 ms. PR #2860 (normalize barato + texto de búsqueda a trozos antes de filtrar): INP 104 ms, tarea larga 394 ms, TBT 693 ms, mismo recuento. Falta: verificar en producción tras desplegar y cerrar. Informe .ci/primera-busqueda-2026-12-24.md
