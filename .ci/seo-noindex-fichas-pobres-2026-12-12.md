# SEO noindex de fichas pobres (12/12/2026)

## Medición (24.135 fichas publicadas; `.ci/medir_fichas_pobres.py`, sin red)
- Sin sinopsis: 19.276 (79,9 %) · portada provisional: 2.027 (8,4 %) · sin precio: 1.309 (5,4 %) · sin autor con biografía ni foto: 21.254 (88,1 %).
- Con 4 carencias a la vez: 435 (1,80 %); 3 o más: 2.506 (10,4 %, ya demasiado, y 991 tienen precio vigente); 2 o más: 73,7 %.
- De las 435, 27 tienen enlace de producto /dp/ de Amazon; ninguna tiene precio vigente.

## Regla implementada (`ficha_pobre` en `scripts/build-reading-catalogue.py`)
noindex,follow si: sin sinopsis + portada provisional + sin precio + sin autor con biografía/foto + sin enlace /dp/ ni `url_amazon_afiliada`.
Resultado: 408 fichas (1,7 %), 0 con enlace Amazon de producto. El sitemap las omite solo (ya excluye noindex). Si la ficha gana un dato, vuelve a indexarse en la siguiente construcción.
Comprobado: test `tests/test-reading-poor-book-noindex.py` OK; construcción completa OK (24.135 libros, 408 con noindex); sitemap regenerado sin ellas.
No ejecutado: `tests/test-reading-catalogue.py` falla igual sin construir antes (falta recomendaciones/index.html); CI de la PR.

## Parte 2 (carga nocturna 48915374115: success, 6 h)
Datos leídos de la PR 2143 «Actualizar catálogo de lectura 2026-12-12» (aún BLOCKED, sin fusionar):
- Fotos de autores: 505 de 3.656 (en main: 501 de 3.513). Biografías breves: 596.
- Sinopsis: 4.868 de 25.127 publicados, igual que antes (la carga no añade resúmenes).
- `formatos_perdidos.py` (fecha 12/12): Kindle 6.120, audiolibro 729; pendientes de buscar 21.146 (método 20.176, nuevos 969), relleno ≈ 17 días.
- `isbn-9788409905829` ya tiene ebook y `formatos_amazon_buscados` = 2026-12-12 (publicado 10/12): sí se busca. El otro ISBN de Kindle/audio no estaba identificado en la tarea: no comprobado.
- Límite diario de Amazon: no investigado, porque los libros sí se buscan (relleno de 1.200 al día).
- Ejecución 48931723577 sigue en cola. `formatos_perdidos.py` falla en Windows con cp1252 salvo `PYTHONIOENCODING=utf-8`.
