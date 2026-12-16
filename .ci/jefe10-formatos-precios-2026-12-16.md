# jefe10 — formatos y precios (16/12/2026)

Rama `jefe10/formatos-precios`. Ejemplo de David: «Días en blanco: Poesía Completa» (isbn-9788401043116).

## 1. Formatos omitidos (tapa dura que no sale)
- **Causa raíz**: la carga no la trae, no el render. `discovery_reason` devolvía `None` si el libro ya tenía Kindle y audiolibro, así que ese libro **no entraba jamás** en la búsqueda de formatos (getVariations, que sí trae las ediciones hermanas en papel). El render no colapsa: con precio salen las dos (test con `format_box` en ficha y tarjeta).
- **Cifras antes** (catálogo publicado, 26.125): con ambos digitales 849; de ellos con un solo papel **681** (no se buscaban nunca). Con tapa blanda y dura en datos 307; mostradas las dos 157; **150** con las dos en datos pero una sin precio → ocultas por diseño (`purchase_formats`, decisión del 08/11: un formato sin precio comprobado suele estar agotado o ser de otra edición).
- **Arreglo**: «completo» = los cuatro formatos; los 681 entran en el relleno `metodo` (~1.200 libros/día, recientes primero).
- **Después**: no medible hoy. Solo Amazon dice si existe la otra edición y aquí no hay credenciales de Creators; el cierre se verá en las cargas siguientes (ver PENDIENTES).

## 2. Precio de audiolibro
- **Causa raíz**: Creators devuelve como precio el de socio de Audible (70 % del público) y el público como `savingBasis`; la web publicaba el primero (10,84 € = 0,70 × 15,48 €). La web ya ocultaba el «-30 %» desde el 05/11 pero seguía publicando el precio de socio.
- **Antes**: 438 de 857 audiolibros con precio de socio (razones 0,688–0,701; ninguna entre 0,70 y 0,95). **Después**: 0 (datos reparados en esta PR; test sobre el catálogo real).
- **Detector único** `reading_amazon_market.precio_de_socio_audible`, usado por la entrada (`select_offers` publica el público), por el reparador (`precio_incumple`/`repara_precios`) y por el contrato `test_market_published_offer_chronology`. Script puntual: `scripts/reparar_precio_socio_audible.py`.
- **Kindle**: sin evidencia de precio de socio en los datos (ebooks con referencia 0,95 son el papel, ya filtrados). `select_offers` ya descarta listados con `type` (suscripciones) y ofertas `PRIME_EXCLUSIVE`/no `ALL` (test existente en `tests/test_reading_amazon_market.py`). Límite: la API de Creators no se ha podido consultar aquí.

## 3. Afiliación
- **Medido**: 26.125 fichas, 111.851 enlaces `amazon.es` de la caja de formatos (papel, Kindle, audio y pruebas): **0 sin `tag=davidporto-21`**. 10 fichas al azar con papel+Kindle+audio: tag en los tres. Test de clase sobre una cuarta parte del catálogo en la PR, además de `tests/test-amazon-affiliate-tag-everywhere.py` (115 páginas).
- **Respuesta para David** (según `.ci/amazon-afiliados-enlaces-2026-12-14.md`, tarifas oficiales de Afiliados España): 
  - **Kindle**: sí. Un libro Kindle comprado tras entrar por `/dp/ASIN?tag=davidporto-21` paga el **5 %**. La prueba de Kindle Unlimited (`/kindleunlimited?tag=`) paga **3 €** por alta; el propio KU como producto, 0 %.
  - **Audible**: el audiolibro `/dp/ASIN?tag=` paga el **5 %** si se compra suelto (no si el socio lo canjea con crédito). La prueba gratis de Audible (`/hz/audible/mlp/mdp/discovery?actionCode=…&tag=`) paga **10 €** por alta de prueba y **15 €** por suscripción de pago. Ya está con la URL oficial de la tabla.
  - No comprobado: que Amazon acredite de verdad las bonificaciones (David debe mirar Afiliados → Informes → Bonificaciones; ya en PENDIENTES) y la URL que genera SiteStripe.
- No hubo enlace sin tag ni destino que no pague: sin cambios de código.

## Verificado
- Tests nuevos fallaban antes (6 de 10) y pasan después. 339 tests de amazon/market/reparar/formatos/lecciones en verde, 122.773 subtests (incluye el contrato de precios sobre el catálogo real).
- `tests/test_reading_amazon_market.py`: se ajustó un caso que codificaba «completo = solo digitales».

## Pendiente
- Páginas regeneradas por Actions (workflow regenerar-pr) y CI de la PR; la tapa dura solo aparecerá cuando el relleno llegue a cada libro.
- Medir después de varias cargas cuántos de los 681 ganan su otra tapa.
