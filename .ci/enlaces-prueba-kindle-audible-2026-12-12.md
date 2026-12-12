# Enlaces de prueba Kindle Unlimited / Audible en la ficha (12/12/2026)

## Cambios
- `scripts/build-reading-catalogue.py`: `audible_trial` pasa a `trial_links`. Bajo la caja de formatos de la ficha (no en tarjetas compactas), en texto pequeño:
  - «Prueba Kindle Unlimited» (`https://www.amazon.es/kindleunlimited?tag=<tag>`) solo si el libro tiene ebook con precio comprobado.
  - «Prueba Audible» (la URL de prueba que ya usaba la web, `membership/plus?actionCode=…`) solo si hay audiolibro con precio comprobado.
  - Etiqueta: la de los enlaces de compra del propio libro (`davidporto-21`); sin etiqueta no se ofrece nada.
  - `rel="sponsored nofollow noopener noreferrer"` (supera lo pedido) y aviso: enlaces de afiliado y pruebas gratuitas que después se renuevan de pago.
- `data/analytics-events.json`: evento `kindle-unlimited-prueba-ficha`.
- `tests/test_reading_formats.py`: test nuevo y recuento de `rel` ajustado.
- Sin tocar workflows ni CSS (reutiliza la clase `catalogue-formats__audible` ya existente).
- No se añadió el enlace del bonus de 15 € (discovery) por no estar en la lista de enlaces pedidos.

## Peso (HTML de la caja de formatos, bytes)
- Libro con Kindle: 1210 → 1683 (+473). Con Kindle y audiolibro: 1315 → 2062 (+747; antes ya llevaba ~200 del enlace Audible suelto).

## Verificaciones
- `pytest tests/test_reading_formats.py`: 10 passed.
- `check-analytics-taxonomy.py` y `test-amazon-outbound-events.mjs` NO terminaron en local (>10 min, escanean todo el repo con `.worktrees`); se dejan a la CI. Procesos locales cerrados.

## Pendiente
- Ver el verde de la PR y el auto-merge.
- Comprobar en tienda que el enlace `kindleunlimited?tag=` conserva el tag (no verificado en Amazon).
