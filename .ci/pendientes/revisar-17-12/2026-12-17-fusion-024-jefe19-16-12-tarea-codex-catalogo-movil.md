---
estado: "[x]"
prioridad: "normal"
tarea: "jefe19 16/12: tarea codex catalogo movil (~/ia/tarea-codex-catalogo-movil.txt) NO ejecuta…"
pr: "#2370"
---
jefe19 16/12: tarea codex catalogo movil (~/ia/tarea-codex-catalogo-movil.txt) NO ejecutada tal cual; jefe12 (#2370) cubre movil tactil. Huecos sin cubrir: contar recargas de pagina al Aplicar en 390x844, y valores sin libros desactivados en precio/paginas/fechas (hoy solo facetas). Pendiente: sesion nueva que amplie recorrido-bugs-movil, tras fusionar #2370.
  - 23/12: SIGUE. recorrido-bugs-movil.mjs no cuenta recargas al Aplicar (0 comprobaciones de reload). Arreglado aquí el ReferenceError «s is not defined» que lo rompía desde #2695. Tras #2695 salen hallazgos nuevos por revisar: casillas que no cambian (15), compartir sin efecto, scroll tras paginar y timeout de page.goto en iPhone
  - 23/12: recorrido-aplicar añade aplicarSinRecarga y valoresSinLibros; halló desde=2027-10-26 pulsable con 0 libros y se arregla el límite de fechas/precio en reading-catalogue.js. [x] tras desplegar si QA_SOLO=filtros da 0 hallazgos.
  - 24/12: #2820 desplegada (Pages 21:49 UTC); qa/recorrido-bugs-movil.mjs QA_SOLO=filtros contra producción: 0 hallazgos en Pixel 7 e iPhone 13.
