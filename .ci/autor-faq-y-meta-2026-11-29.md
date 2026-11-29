# Páginas de autor y meta de ficha (29/11/2026)

Rama `fix/autor-faq-y-meta`, apilada sobre #1636 (ronda 2 de GPT contrastada con código y datos, e issue #1660).

## Hecho
- «Último libro» usa `is_released`: sin fecha o con mes/año futuro no cuenta (9 libros afectados).
- «Próximo libro» nombra todos los títulos del mismo día, sin repetir ediciones (97 autores con más de uno).
- Organizaciones y colectivos dejan de ser `Person` en la ficha del libro y en el índice de autores.
- `datePublished` se compara con el día de referencia, no con `fecha_actualizacion`.
- Meta: la sinopsis editorial si existe (840 de 3.267 fichas con texto propio); el JSON-LD de la página lleva el mismo corte.

## Comprobado
- `test_reading_author_page` y `test_reading_catalogue_geo`: 16 tests, 2 saltados (páginas generadas fuera del worktree reducido).

## Descartado o aparte
- `sameAs` por fuente, `knowsAbout` e ID interno de homónimos: sin casos medidos en el catálogo que lo justifiquen.

## Pendiente
- Regenerar páginas y Pagefind tras fusionar #1636 y fuera de la carga (siguen versionadas); abrir la PR con la CI completa.
- Medir el CTR de las fichas con meta nueva a los 28 días.

## Rondas GPT 3 y 4 (contrastadas con el código y los datos)

Implantado:
- IndexNow en lotes de 10.000 sin recortar: el máximo es por petición y las bajas no están en el sitemap. Un lote fallido no frena los demás y deja el job en rojo. No se añade cola persistente: si el job falla se relanza con el mismo artefacto.
- `publisher.url` también para los sellos del catálogo (4.645 libros no tenían URL). De los 2.630 con `editorial_slug`, 0 enlaces rotos (la ronda 3 lo daba por sospechoso).

Descartado:
- noindex por falta de sinopsis: se enriquece en la carga (#1658).
- `Product`/`Offer`: los precios son de Amazon y la compra es externa; sin valor medido.
- Canónica común por obra: `group_editions` es heurística de presentación.
- Hash en el título: `book_title` ya usa el ISBN; quedan 4 páginas con hash.
- `sameAs` a búsquedas genéricas: 0 casos en 13.487 libros.
- `datePublished` y tipo de autor: ya corregidos en esta rama.
- llms.txt reducido y segundo benchmark con API de pago: sin consumo demostrado o con coste.

## Ronda 5

Implantado: publicado = ya pasó el último día posible (afectaba a `isbn-9788410171985`, 2026-11); índice de autores por género una vez por build, no por página; «Descripción» en vez de «Sinopsis de la editorial» si no la hay; textos que prometían todas las ediciones o ningún lanzamiento.

Anotado sin tocar la carga: un cambio solo en `reading-authors.json` espera a la siguiente publicación; el subproceso de backfill no tiene plazo propio. Las fichas de autor con 0–1 libros no rompen el contrato (la página deja de generarse).

Pendiente: esta PR cambia páginas generadas; hay que regenerar sobre main tras #1636. `tests/test-indexnow.py` no se pudo dar por bueno en local (el sparse no tiene la clave raíz); lo cubre la CI.
