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

## Parte 2 (carga nocturna)
Pendiente: la carga 48915374115 seguía `in_progress` (5 h 49 min) y la 48931723577 `pending` al terminar la parte 1. Ver sección final cuando acaben.
