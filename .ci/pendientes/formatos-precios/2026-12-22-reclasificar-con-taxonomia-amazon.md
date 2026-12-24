---
estado: "nota"
prioridad: "alta"
tarea: "Reclasificar todos los libros actuales con la clasificación nueva de Amazon (tipo, género, subgénero)"
pr: ""
---
David 22/12: sustituir la clasificación vieja por los nombres de Amazon en todo el catálogo.
  - 24/12: regla de migas -> rutas en generador y builder (aplicar_migas); 14.973 libros con ruta de Amazon, 8.882 heredadas marcadas, 4.419 sin ruta. Informe .ci/reclasificar-taxonomia-amazon-2026-12-24.md. Falta QA tras despliegue.
  - 24/12 (conciliación): fusionadas aquí «Cruzar departamentos de Amazon con nuestras categorías» (lo sustituyen las rutas por migas: data/reading-amazon-rutas.json en main, generado 24/12, 23.855 libros y 8.882 heredadas) y «Copilot QA de todos los filtros» (se hace en la QA tras el despliegue de esta fila). Falta esa QA.
