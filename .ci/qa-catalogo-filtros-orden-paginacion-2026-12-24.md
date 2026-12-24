# QA del catálogo: filtros, orden y paginación (24/12/2026, noche)

Contra https://davidportodiaz.com/recomendaciones/ (publicado), Playwright oculto, un navegador y una pestaña cada vez.

## Qué se probó
Formatos: móvil táctil 320, 360 y 390 px · tableta 768 y 1024 · portátil 1366 · escritorio 1920 · 390 px con el texto al 200 %.
En cada uno (script de recorrido propio, no versionado):
- Cascada grupo → género → subgénero: el recuento del hijo es el que sale al pulsarlo; Atrás/Adelante del navegador; quitar el chip vuelve al nivel anterior.
- La tarjeta enseña la categoría filtrada (todas las tarjetas visibles llevan el enlace del nivel elegido); todas las tarjetas de una fila miden lo mismo; sin desborde lateral.
- Combinación con Kindle (ruta /kindle/, categoría conservada, todas las tarjetas con Kindle), recargar y abrir la URL en otra pestaña (mismos libros), quitar Kindle; precio máximo y fecha «desde» (ninguna anterior a 2020); búsqueda por editorial.
- Los 8 órdenes: los que no son de precio no cambian el recuento y ordenan (fecha y páginas); los de precio pasan a ese formato (decisión #2617) y todas las tarjetas lo tienen.
- «Incluir próximamente» (24.188 → 26.071 y vuelta), novedades (61), próximos (1.883, ninguno ya publicado), Audiolibros (1.190).
- Paginación: Siguiente, sin libros repetidos, Atrás del navegador, recarga en la página 2, Anterior, y páginas fuera de rango (544 y 530 → 504).
- Panel móvil: se abre, el foco entra y se queda dentro con Tab, Escape lo cierra y el foco vuelve a «Filtrar».
- También se pasaron los QA del repo contra producción: catalogue-device-matrix (11 perfiles, CLS ≤ 0,002) y catalogue-pagination-shareable-url, los dos en verde.

## Fallos y arreglo (en esta PR)
1. **/recomendaciones/kindle/ y /audiolibros/ sin paginación hasta tocar un control**: 48 libros de 7.784 (o de 1.190) y ningún enlace a la página 2, ni bajando hasta el final. La hidratación espera al primer toque en un control y esas vistas no traen paginador estático.
2. **La página 1 decía «Página 1 de 544» con 504 páginas** en la vista que se ve (el paginador estático cuenta también los 1.883 próximos). El recuento de encima decía 24.188.

Arreglo para toda la clase (`assets/reading-catalogue.js`, `renderPrePager`): antes de hidratar se pinta un paginador de la vista visible (recuento pregenerado ÷ tamaño de página), con enlaces `#pagina=N`. El hashchange hidrata y abre esa página, y `renderPagination` reutiliza ese nav. Si la hidratación falla, se quita y vuelve el estático. Sin JS no cambia nada.
Prueba: `qa/catalogue-pagination-shareable-url.mjs` abre /, /kindle/ y /audiolibros/ sin forzar la hidratación y exige «Página 1 de ⌈recuento/tamaño⌉». Después pulsa Siguiente de verdad y espera otros libros. Con el JS publicado falla («544 frente a 504») y con el JS de la PR pasa entera (`QA_LOCAL_JS=assets/reading-catalogue.js QA_ORIGIN=https://davidportodiaz.com`). Mi recorrido de los 8 formatos con el JS de la PR: 8/8 OK.

## No son fallos (QA desfasados, no se tocan aquí)
- `qa/catalogo-cascada-produccion.mjs` falla en móvil: la fila de grupos esconde los que no caben y deja «Ver todas» (fila 004, 24/12). El script sigue esperando ver los 8.
- `qa/catalogo-filtros-orden-recorrido.mjs` espera que ordenar por precio no cambie el recuento, pero desde #2617 ese orden pasa a su formato.
- Con `selectOption` de Playwright, sin foco previo, el orden no se aplica: la hidratación espera a un pointerdown, focusin o keydown. Una persona siempre lo dispara.

## Para David (diseño, no tocado)
- 390 px con el texto al 200 %: los botones flotantes (Telegram, «?» y chat) tapan «Audiolibros» y parte de la barra «Filtrar · 3 activos». Captura: `.ci/qa-catalogo-2412-texto200-flotantes.jpg`. ¿Se esconden o se apartan con el texto grande?
- Las páginas estáticas /recomendaciones/pagina/N/ (sin JS o para buscadores) cuentan el catálogo entero: «26.071 libros», próximos incluidos.

## Pendiente
- Ver en producción, tras desplegar, que /kindle/ enseña «Página 1 de 163» al cargar.
