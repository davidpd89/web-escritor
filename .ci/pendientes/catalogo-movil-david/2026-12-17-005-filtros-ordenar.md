---
estado: "[ ]"
prioridad: "normal"
tarea: "Filtros/ordenar:"
pr: ""
---
4. Filtros/ordenar:
   - Pulsar «Filtrar» recarga la página y a veces se queda pillado → testeo a fondo (móvil).
   - Al elegir el primer filtro, desplegar automáticamente el siguiente.
   - Botones «Ordenar / Filtrar» en azul, no negro; con filtros activos el texto se rompe («Filtr ar · 8 activo s»).
   - «No hay libros con estos filtros»: el bloque «Cuaderno» no pinta nada ahí; quitarlo si no aporta SEO. Al aplicar filtros no sube a los resultados: llevar al inicio de los resultados.
   - Filtros dependientes: desactivar (o marcar con 0) los valores que no tienen libros dado lo ya elegido, para filtrar solo sobre lo que existe.
  - 24/12 (Playwright 390x844 en producción): HECHO no recarga (solo cambia el hash), al elegir Género se abre Subgénero, Ordenar/Filtrar en azul y «Filtrar · 1 activo» en una línea, al aplicar baja a los resultados, valores sin libros se ocultan (reading-catalogue.js:527). QUEDA: el estado vacío sigue enlazando a /cuaderno/ («Explorar las guías de lectura»): decisión de David.
