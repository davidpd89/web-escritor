---
estado: "[ ]"
prioridad: "normal"
tarea: "Buscador (jefe19 16/12, informe .ci/jefe19-buscador-indice-2026-12-16.md): LCP en frío ya…"
pr: ""
---
Buscador (jefe19 16/12, informe .ci/jefe19-buscador-indice-2026-12-16.md): LCP en frío ya OK (3,6 s; el índice no se pide en frío). Queda la PRIMERA BÚSQUEDA: ~8-12 s de hilo bloqueado (CPU x4) por crear 26.125 tarjetas en el DOM + normalizar. Causa: el diseño (una tarjeta DOM por libro). Arreglo real = no crear DOM de las ocultas (refactor de reading-catalogue.js); cambiar setAttribute por HTML NO ayuda (medido).
