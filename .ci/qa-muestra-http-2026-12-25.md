# QA por HTTP de una muestra aleatoria (25/12/2026)

Muestra con semilla fija 20261225 (`scripts/qa_muestra_http_semilla.py`, sobre los sitemaps publicados): 80 fichas de libro, 40 de autor, 20 de editorial (alguna de editorial es una página `/pagina/N/`). Más las 32 sagas publicadas. Sin navegador. Comprobador: `scripts/qa_muestra_http.py` (hay que copiar los sitemaps y `muestra.json` junto al script; no es contrato de CI).

Por página: título, canonical (único e igual a la URL), descripción (longitud y cierre), JSON-LD válido, Book coherente con lo visible (autor, ISBN, fecha, editorial, nombre, precio de cada Offer), migas HTML y JSON-LD con destino 200, imágenes 200 y con atributo alt, enlaces de Amazon con `tag=davidporto-21` y rel sponsored (amzn.to se acepta tal cual), plantillas rotas (undefined, None, null, NaN, {{, fecha ISO, espacios/puntos/comas dobles, entidades), un h1, sin saltos de encabezado, ids únicos.

## Resultado
- 140 páginas de la muestra: 0 fallos reales tras afinar el comprobador (los primeros 140 rojos eran falsos positivos del propio script al aplanar el HTML).
- 32 sagas: el orden «Libro N» es creciente sin repetidos y todas las fichas enlazadas dan 200. Fallos de CLASE (arreglados en esta PR):
  1. La meta description de las 32 sagas se cortaba a media frase con «…» (summary de 170+ caracteres pasado por `visible_meta`). Ahora `saga_meta_description` da una frase entera de ≤160.
  2. «Saga de Mar M. G.. La numeración…»: punto doble tras un autor abreviado (1 saga hoy, clase: cualquier autor que acabe en «.»).
- Prueba: `tests/test_paginas_saga.py::test_meta_description_is_a_whole_sentence_and_no_double_period`.

## Observaciones (no son fallos de plantilla; a decidir por David)
- Las fichas con libro anterior/siguiente no existen: la ficha solo enlaza a la página de su saga («Orden de lectura de la saga…»). En la muestra, 0 de 80 fichas tienen saga, así que ese enlace solo se comprobó en las 32 páginas de saga (el orden es el correcto).
- 61 de 80 fichas enseñan precio en «Formatos y precios» pero su JSON-LD no lleva Offer: es la regla vigente (`offer_is_current`, OFFER_MAX_DAYS=3, no publicar ofertas con precio viejo). En las 19 con Offer, el precio coincide con el visible. Es decisión de producto, no se cambia.
- Las imágenes de «También te puede interesar» llevan alt="" (decorativas dentro de un enlace con texto); se cuentan como alt presente.

## Verificado / pendiente
- Verificado en local: `tests/test_paginas_saga.py` (8 ok), los 4 contratos previos al push (58 ok), `puerta_previa.py`: fallan 4 contratos que leen artefactos generados ausentes en el worktree (ics, primary-destination-parity, card-title-integrity, reading-catalogue, release-calendar), ajenos al cambio; los cubre Actions.
- Pendiente: ver en main que `build-reading-catalogue` regenera las sagas con la meta nueva y repetir el comprobador sobre las sagas tras el despliegue.
