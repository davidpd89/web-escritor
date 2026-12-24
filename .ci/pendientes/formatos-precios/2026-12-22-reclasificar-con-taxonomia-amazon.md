---
estado: "nota"
prioridad: "alta"
tarea: "Reclasificar todos los libros actuales con la clasificación nueva de Amazon (tipo, género, subgénero)"
pr: ""
---
David 22/12: sustituir la clasificación vieja por los nombres de Amazon en todo el catálogo.
  - 24/12: regla de migas -> rutas en generador y builder (aplicar_migas); 14.973 libros con ruta de Amazon, 8.882 heredadas marcadas, 4.419 sin ruta. Informe .ci/reclasificar-taxonomia-amazon-2026-12-24.md. Falta QA tras despliegue.
  - 24/12 (conciliación): fusionadas aquí «Cruzar departamentos de Amazon con nuestras categorías» (lo sustituyen las rutas por migas: data/reading-amazon-rutas.json en main, generado 24/12, 23.855 libros y 8.882 heredadas) y «Copilot QA de todos los filtros» (se hace en la QA tras el despliegue de esta fila). Falta esa QA.
  - 24/12 QA en producción hecha (.ci/qa-reclasificacion-amazon-2026-12-24.md): desplegado (10/10 índice y fichas); los 10 tipos de libro devuelven libros y su recuento = índice en 390 px y escritorio; géneros dentro de cada tipo cuadran; sin nombres fuera de la taxonomía ni casillas vacías. Queda una decisión de David: 227 libros infantiles (grupo antiguo) que Amazon pone solo en categorías de adultos (p. ej. colección Triceratops en Mascotas); ¿se fuerza Infantil y juvenil o se respeta Amazon?
  - 24/12: decidido, se respeta Amazon tal cual (David: «categorizado como Amazon»). Filtros revisados en .ci/filtros-se-entienden-2026-12-24.md; falta repetir qa/catalogo-filtros-se-entienden.mjs en producción tras desplegar.
