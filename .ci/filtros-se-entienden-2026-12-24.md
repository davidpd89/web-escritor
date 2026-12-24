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

## Segunda vuelta, tras la revisión de David (24/12, tarde)
La primera no usó el panel a clics habiendo bajado por la lista; David encontró fallos que la prueba no miraba.
7. Al filtrar habiendo bajado, la página acababa al final (de 11.900 a 3.900 px con 5 libros). Ahora sube al principio de los resultados (`showResultsTop`) y la casilla pulsada no se mueve en el panel (`holdInPlace`).
8. Raya doble bajo «Filtros» (el `<script>` de las rutas iba delante y anulaba `:first-child`) y raya ausente entre «Precio» y «Páginas». Una por sección.
9. «Género», «Subgénero» y «Sub-subgénero» abiertos medían hasta 7.900 px. Cada lista se desplaza dentro de su sección (18,5 rem), con el tipo de libro fijo arriba y un degradado que avisa de que hay más; sin «Ver todas».
10. «Solo ediciones especiales» → «Ediciones especiales» (el nombre era nuestro, no de Amazon).

Prueba nueva: `qa/catalogo-panel-uso-real.mjs` (clics y toques al azar con semilla, bajando por la lista). Web actual, 24 pasos: 86 fallos. Rama con datos de producción: 0 fallos en 1366 px (29 pasos), 1024 px (28) y móvil de 320 px (16); antes de los últimos ajustes, 0 en 390 px (15).
`catalogue-user-profiles` contra la web actual: 88 comprobaciones bien y ninguna mal; cortada por tiempo a los 580 s, sin llegar al final.

## Páginas de género: cómo están
- Botón «Géneros» quitado del menú (#2676). Siguen publicadas, en el sitemap (40), indexables, y enlazadas desde el pie, el catálogo y el mapa del sitio. De 32 inspeccionadas por Google, 29 indexadas.
- Search Console, 24/11 a 21/12: 35 páginas, 55 clics y 1.914 impresiones, de 11.405 clics en toda la web (0,5 %).

## Decisión aplicada
- Los 227 infantiles que Amazon pone solo en categorías de adultos, y los cómics en el mismo caso, se quedan como Amazon: David pidió el 24/12 «categorizado como Amazon».

## Pendiente
- Tras desplegar: repetir la QA sin `--local`.
- Infantil sigue con muchos libros en «Edad sin indicar»: Amazon no da la edad en el listado; la va trayendo la auditoría de fichas.
