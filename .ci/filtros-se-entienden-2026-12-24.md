# Filtros del catálogo: revisión como usuario y arreglos (24/12/2026)

Pedido de David: probar los filtros como un lector, comprobar que las categorías son las de Amazon (#2886, ya desplegada) y corregir lo que falle.

## Comprobado en producción (Playwright, escritorio y móvil)
- Fila de arriba, camino Novela › género › subgénero, Kindle, atrás, recargar y restablecer: bien, con recuentos coherentes.
- 0 de 26.071 libros sin categoría de Amazon. 10 tipos, 74 géneros, 366 subgéneros y 1.066 sub-subgéneros, sin nombres rotos ni repetidos.
- Sin desbordes de 320 a 1024 px.

## Fallos y arreglos
1. «Género» sin tipo elegido mezclaba los 74 en una lista: «Romántica (95)» era de cómic y no lo decía. Los subtítulos por tipo de libro (David, 21/12) se perdieron al crear las casillas de Amazon en el JS. Recuperados; los géneros de dos tipos (Terror, Humor…) van bajo «Novela · Cómic y manga».
2. «Subgénero» y «Sub-subgénero» sin nada elegido dicen de qué género cuelgan, y se encuentran buscando ese género.
3. Con un filtro puesto, 7.835 de 30.112 pares tarjeta-género enseñaban otra categoría (Terror 55 %, Humor 74 %). La tarjeta enseña ahora la filtrada (`routeTags`) y al quitar el filtro vuelve a la suya.
4. Móvil: «Audiolibros» caía solo a una segunda fila. Los tres botones caben en una desde 320 px.
5. «(1 elegidas)» → «(1 elegida)».
6. Infantil: la edad escrita en el título o la sinopsis («A PARTIR DE 3 AÑOS») cuenta (`edad_de_texto`): 153 libros más con edad.

## Verificación de la rama
- `node qa/catalogo-filtros-se-entienden.mjs https://davidportodiaz.com --local`: 71 filtros, 2.588 tarjetas, 0 fallos (JS y CSS de la rama sobre datos de producción). Antes, otra pasada: 90 filtros, 3.136 tarjetas, 0 fallos; mediana por filtro 363 ms, p95 492 ms.
- Pytest dirigidos (fila de arriba, jerarquía, rutas), `test-busqueda-iniciales.mjs` y `check-js-lint.py`: pasan.
- Las baterías `catalogue-filter-matrix` y `catalogue-user-profiles` no acabaron lanzadas en paralelo (navegador caído, 3 GB de RAM libres).

## Decisión aplicada
- Los 227 infantiles que Amazon pone solo en categorías de adultos, y los cómics en el mismo caso, se quedan como Amazon: David pidió el 24/12 «categorizado como Amazon».

## Pendiente
- Tras desplegar: repetir la QA sin `--local`.
- Infantil sigue con muchos libros en «Edad sin indicar»: Amazon no da la edad en el listado; la va trayendo la auditoría de fichas.
