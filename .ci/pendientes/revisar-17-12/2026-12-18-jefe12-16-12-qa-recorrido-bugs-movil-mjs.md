---
estado: "[x]"
prioridad: "normal"
tarea: "jefe12 16/12 (qa/recorrido-bugs-movil.mjs, publicada, Pixel 7 + iPhone 13): pestañas Novedades/Todos/Próximos tardan 4-6 s en activarse tras el primer toque (muestra «Preparando la búsqueda en todo el catálogo…» y la pestaña vieja sigue marcada). Repro: abrir /recomendaciones/ en móvil emulado, tocar «Novedades» sin esperar. Gravedad baja-media (funciona, sin feedback)."
pr: "#2370"
---
jefe12 16/12 (qa/recorrido-bugs-movil.mjs, publicada, Pixel 7 + iPhone 13): pestañas Novedades/Todos/Próximos tardan 4-6 s en activarse tras el primer toque (muestra «Preparando la búsqueda en todo el catálogo…» y la pestaña vieja sigue marcada). Repro: abrir /recomendaciones/ en móvil emulado, tocar «Novedades» sin esperar. Gravedad baja-media (funciona, sin feedback).
  - 23/12: SIGUE en vivo. Novedades 7-8 s, Próximos 10-14 s, Todos 4 s en el primer toque (Pixel 7 e iPhone 13). Misma causa que la fila 026 (crear el DOM del catálogo entero)
  - 23/12 pestanas-toque: misma causa que la fila 026; arreglo en la rama perf/pestanas-primer-toque-2026-12-23 (ver su nota e informe .ci/pestanas-primer-toque-2026-12-23.md). Pendiente: recorrido-bugs-movil en vivo tras desplegar.
  - 24/12 verificado en producción tras #2828: recorrido-bugs-movil (Pixel 7 + iPhone 13) ya no da el fallo de pestañas; medir-primer-toque: pestaña marcada 78 ms, tarea larga máx 276 ms, TBT 1,0 s, INP 192 ms (medianas, CPU x4).
