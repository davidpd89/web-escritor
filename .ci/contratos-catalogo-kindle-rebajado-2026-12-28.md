# Contratos del catálogo rojo en main (28/12): Kindle rebajado y Kindle+

Fecha: 2026-12-28. Rama: `fix/kindle-descuento-sin-prueba`.

## Causa

- Run rojo 52290577063 (6be07f644) https://github.com/davidpd89/web-escritor/actions/runs/52290577063
- Fallos: `test_reading_formats.FormatBoxTest.test_discounted_kindle_shows_its_price_instead_of_the_trial` (nuevo)
  y las paridades de Amazon `test-reading-amazon-primary-destination-parity.py` y
  `test-reading-amazon-edition-links-parity.py` (rojas desde antes del 27/12, ya en 52245166493).
- El fallo nuevo lo trajo #3352 (9e33a9b62): `format_box` pone a propósito, bajo el Kindle rebajado, la fila de
  prueba Kindle+ sin compra («Rebajado y además en Kindle+: las dos cosas», 28/12). La prueba seguía con la regla
  anterior (la rebaja escondía la prueba). El código es el comportamiento pedido; la prueba estaba desfasada.
- El primer rojo citado por el vigilante (7375d327e, run 52285518092) fallaba por `test_market_published_offer_chronology`
  y las dos paridades; la cronología la arregló #3353.

## Cambios

- `tests/test_reading_formats.py`: la prueba exige precio rebajado con insignia, debajo la fila Kindle+ sin
  `data-purchase-format` ni `data-buy-href`, una sola compra de ebook y la prueba de Audible.

## Verificaciones

- Local: `tests/test_reading_formats.py` 22 ok; puerta rápida (4 ficheros) 62 ok; `puerta_previa.py` en verde.
- Las dos paridades de Amazon las arregla la PR #3354 (rama `main-en-verde`, de otro trabajador; no se duplica).

## Pendiente

- Ver resultado del despacho del workflow (ver salida de la sesión / PR).
