---
estado: "nota"
prioridad: "alta"
tarea: "Filtros en cascada tipo Pasajes: grupo > género > subgénero con chips y × (feat/filtros-cascada)"
pr: ""
---
David 22/12: Novela marcaba 7 tipos que no son géneros de novela, al quitarla salía todo y Cómic y manga salía dos veces. Rehecho como un solo camino: chips arriba, hijos con recuento debajo; Novela y grupos de un tipo bajan directos a géneros. Verificar en producción y con Copilot.
  - diseño, con David. Código en main (#2701, #2717, #2728); falta verificar en producción y con Copilot.
  - QA en producción 24/12 (qa/catalogo-cascada-produccion.mjs; escritorio, Pixel 7, iPhone 13 emulado; 2 vueltas): OK Novela baja a sus 12 géneros (+ Poesía y Teatro), sin facetas repetidas, recuento de cada hijo = libros al pulsarlo (todos los hijos de los 8 grupos), URL refleja el filtro. FALLO arreglado en la PR qa/cascada-produccion-2412: Atrás salía de la página (replaceState) y quitar Poesía/Teatro volvía a todo el catálogo. Falta repetir el script en producción tras desplegar y cerrar con x.
