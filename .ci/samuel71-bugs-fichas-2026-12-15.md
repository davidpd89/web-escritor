# samuel71 · ronda exploratoria de fichas (15/12/2026)

Zona: fichas de libro, autor, editorial, género, «novedades de la semana», relacionados. Sin catálogo/filtros (samuel70) ni resto del sitio (samuel72).

## Cómo se probó
- Producción (https://davidportodiaz.com): es el mismo código que main y las páginas generadas no están en git.
- `qa/fichas-lector-exploratorio.mjs`: Playwright `chromium.launch()`, 390x844 táctil y 1280x800, 60 fichas variadas (muestra con semilla de todo el sitemap: sin portada, saga, preventa, sin precio, títulos largos) + 30 autores, 18 editoriales, 12 géneros y novedades de la semana. Por página: consola/pageerror, 4xx/5xx, desbordamiento horizontal, texto cortado, solapes, imágenes rotas, foco, desplegables, carrusel de relacionados, botones de compra (destino, tag, noopener), enlaces internos (autor, editorial, género, migas, Anterior/Siguiente), recuentos, tarjeta → ficha → atrás.
- `qa/fichas-toques-tapados.mjs`: baja cada página y comprueba con `elementFromPoint` que nada fijo tapa un enlace.
- Análisis de datos de los 26.213 libros (fecha futura, precio, autor, sinopsis de otro libro, páginas, texto basura).
- ~250 recorridos página×vista (3 pasadas). Capturas a 1x vistas a mano.

## Fallos arreglados
| Fallo | Reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Título «Sin Prestar Atención: null» (3 libros: 9789564144450, 9781387426133, 9781944508517) | abrir la ficha | la fuente trae el subtítulo vacío como el texto «null» y `tidy_title` no lo quitaba | `tidy_title` quita `: null/none/undefined/nan` final; los 3 libros reparados con `repair_titles`; regla `texto_nulo` en `reparar_en_origen` y contrato en la puerta | `tests/test_ficha_lector_exploratorio.py` (`TituloConSubtituloNuloTest`, `CatalogoRealTest`) |
| «1 páginas» / «Consta de 1 páginas» (20 libros + 3 textos propios) | ficha 9788445019658 | recuento con plural fijo en 7 sitios del builder y en la alta (`make_book`) | `etiqueta_paginas()` en `reading_titles.py`, usada en todos; `normalizar_sinopsis` corrige lo guardado; datos reparados | `EtiquetaPaginasTest`, `CatalogoRealTest` |
| Coma sola al inicio de línea en autores con varios nombres largos (móvil) y párrafo 40 px más alto | 390 px, `/recomendaciones/libros/a-practica-ludica-na-escola-9781409256168/` | `.catalogue-author a{display:inline-block}`: con el nombre partido en dos líneas la coma pasa a la línea siguiente (medido: coma a x=148 antes, tras el enlace después) | `display:inline; padding-block` en la ficha y en la tarjeta; `reading-catalogue.css?v=106` | `AutoresEnLineaTest` (+ comprobación en navegador con el CSS inyectado) |

## Sin arreglar (motivo)
- Sinopsis cortadas por la fuente con «…» (p. ej. los-cinco-acuerdos-de-la-pareja-9788411193832): PR #2311 (sinopsis-cortadas), no se duplica.
- Pie Anterior/Siguiente y su índice: PR #2314; sellos finos: #2306; guía/botón autores: #2317.
- Precio 531,00 € (9788417890063) y 1,20 € (9788495766717): posible error de lectura del precio en Amazon; no hay regla objetiva para distinguirlo de un precio real. Pendiente de decidir un tope por formato.
- Autor «O.r.o .» (9789403948669), «Anselmo Petite ((O S B ))», autor sin tilde en la sinopsis y con tilde en la cabecera («Alvarez»/«Álvarez»): datos de la fuente; sin regla general segura.
- `ERR_BLOCKED_BY_ORB` en 3 portadas `-320.webp` de github.io: las URLs devuelven 200 al repetirlas; fue limitación de ritmo del alojamiento durante la prueba, no reproducible.
- Falsos positivos descartados: «176 libros» vs 74 tarjetas en novedades (son 12 por día + «Ver los N»), 1.701 libros vs 56 tarjetas en géneros (paginado), solapes de enlaces en línea que se parten en dos líneas, aviso «¿Te enseño esta página?» y botones flotantes (diseño).
- Sin errores de consola, sin 4xx/5xx en las páginas, sin desbordamiento horizontal, enlaces de autor/editorial/género/migas sin roto en la muestra.

## Verificaciones
- `pytest tests/test_ficha_lector_exploratorio.py tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py`: 43 passed.
- Tests de lo tocado (display_title, title_editorial, intake_pipeline, book_title_cribado, asset_versions_rapido, versioned_css): 53 passed.
- No ejecutables en este worktree ligero (necesitan `recomendaciones/` generado, lo construye la CI): `test_reading_card_contract::test_published_cards_respect_the_contract`, `test_check_asset_versions_raiz`.
- Pendiente: CI de la PR.

## Continuar
Prompt: «Repo web-escritor, rama samuel71/bugs-fichas: mirar el resultado de la CI de la PR y, si hay rojo, arreglarlo; luego decidir el tope de precio por formato (531 €) con los datos de Amazon.»
