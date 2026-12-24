# t19 — homogeneidad entre tipos de página (2026-12-24)

Web: https://davidportodiaz.com. 14 tipos × 2 páginas (portada, catálogo, kindle, audiolibros, ficha, autor, editorial, categoría, blog, mis libros, contacto (/prensa, /lectores-beta/enviar-manuscrito/), recursos, convocatorias, 404) en móvil, tableta y escritorio, con Chromium y WebKit (168 cargas), más una comprobación de los 682 enlaces internos. Playwright en Actions, en la rama temporal huérfana `qa/azar-t19` (run 1: 51677700161, 3 trabajos; run 2: 51678943036, repetición con la página quieta y capturas). La rama ya está borrada. Las migas, los pies, las fechas y los enlaces se revisaron además en local con python/curl. No se envió ningún formulario.

## Fallo real (arreglado)
- **Etiqueta de la tarjeta cortada en seco** — `/recomendaciones/pagina/2/`, en móvil y tableta, con Chromium y WebKit: «Desarrollo personal y autoayuda» mide 194 px y la caja 159-170 px, con `nowrap`, `overflow:hidden` y `text-overflow:clip`, así que se ve «…y autoayu» (captura del run 2). Se repitió con la página quieta (sin `facetsPending` ni `cataloguePainting`). En escritorio cabe. **Gravedad: baja** (es visual; el enlace y su nombre accesible están completos). Arreglo: `text-overflow:ellipsis` con caja de bloque y la misma fila de 24 px (`assets/reading-catalogue.css`), con su prueba en `tests/test_catalogo_etiqueta_elipsis.py`. PR: ver la salida de la sesión.

## Comprobado sin fallo
- La cabecera es idéntica en las 26 páginas no 404 (3 vistas × 2 motores).
- El pie es igual salvo por cambios por contexto: «Guía de esta página» apunta a la propia página, «RSS del Cuaderno» sale en el catálogo y el blog, y «puedes apoyar el proyecto» sale en /herramientas/.
- Las migas visibles coinciden con el BreadcrumbList JSON-LD donde hay ambos (ficha, autor, editorial, categoría, blog, recurso, novedades).
- Convocatorias cuelga de «Libros recomendados»: es intencionado (`build-section-context-nav.py`).
- Sin desborde horizontal, sin imágenes rotas, sin `alt` ausente y sin imágenes sin width/height.
- Sin errores de consola. En las 404 solo aparece el 404 del propio documento, que es lo esperado.
- Compra: todos los enlaces a amazon.es llevan `tag=davidporto-21` y `rel=sponsored`. Los enlaces amzn.to son enlaces cortos de afiliado.
- Precios siempre en formato «9,99 €».
- Enlaces internos: 1 «roto» (`' + href + '` en /), pero es una cadena dentro de un `document.write` en JS, no un enlace. Es un falso positivo.

## Falsos positivos del guion (descartados)
- «SIN MIGAS»: el selector no reconocía `aria-label="Ruta de navegación"`.
- Cinta «Novedad» recortada: es una banda en diagonal recortada a propósito (vista en la captura).
- «COMPRA sin tag» en amzn.to.

## Lista aparte (gusto/SEO, sin tocar)
- Fechas mezcladas: «26/05/2026» (blog, fecha límite de convocatorias, premios, «dato del 23/12/2026» de la valoración en la ficha) frente a «27 de enero de 2027» (fecha de publicación en la ficha, premios). Hay páginas con los dos formatos a la vez.
- El catálogo, /kindle/, /audiolibros/ y /pagina/2/ tienen BreadcrumbList JSON-LD pero no migas visibles, mientras que novedades sí las tiene.
- Sin BreadcrumbList JSON-LD (aunque con migas visibles): /premios, /herramientas/, /lectores-beta/enviar-manuscrito/, /libros/, mis libros, /las-manecillas-del-recuerdo/kindle/.
- Textos de compra distintos para el mismo destino amzn.to: «Comprar», «Comprar en Amazon», «Comprarla en Amazon», «Comprar en Kindle», «edición Kindle».
- Título de /recomendaciones/autores/3-jokseom/ de 72 caracteres, y nombre con guion bajo («3_jokseom»).

## Verificaciones locales
- `tests/test_catalogo_etiqueta_elipsis.py` y `test_reading_affiliate_card_ux.py`, más los 4 tests de la norma: verdes.
- `test_reading_card_contract.py` falla en local porque el worktree parcial no tiene `recomendaciones/index.html` (páginas generadas). Lo cubre Actions.
- `import-reading-sheet.py --check`: OK.
- `puerta_previa.py`: superó los 10 min; se paró y la cubre Actions.

## Pendiente
- Confirmar en vivo, tras el despliegue, que la etiqueta muestra «…» en móvil.

## Procesos
Sin navegador local. La rama `qa/azar-t19` y las carpetas temporales están borradas.
