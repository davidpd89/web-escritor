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
