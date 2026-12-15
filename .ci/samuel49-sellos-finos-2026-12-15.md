# Sellos finos: noindex en fichas de sello con contenido mínimo (15/12/2026)

## Medición (datos reales, origen/main 595dc4e)
877 sellos en data/reading-publishers.json; 850 con libros publicados (27 con 0: no tienen ficha).

| Libros | Sellos | Texto propio | Wikidata | Próximos lanzamientos | Finos (sin texto ni lanzamiento) |
|---|---|---|---|---|---|
| 1 | 11 | 0 | 0 | 0 | 11 |
| 2 | 11 | 0 | 0 | 1 | 10 |
| 3-5 | 266 | 0 | 0 | 31 | (no afectados) |
| 6+ | 562 | 0 | 31 | 221 | (no afectados) |

Hoy no hay ningún texto propio en el repo (`data/reading-publisher-texts` no existe), así que el texto propio no cambia las cifras.

## Regla
`PUBLISHER_THIN_MAX_BOOKS = 2` y `publisher_is_thin()` en scripts/build-reading-catalogue.py: ≤2 libros, sin texto propio y sin próximos lanzamientos →
`<meta name="robots" content="noindex,follow">` en la ficha, `searchIndex: false` en el registro. El sitemap ya excluye las páginas noindex (build-sitemap.py).
La página sigue existiendo y enlazada. Al crecer (3 libros, texto o lanzamiento) se indexa sola.
Antes: 850 fichas indexables. Después: 829 indexables y 21 noindex.

## Comprobado
- tests/test_reading_publisher_thin.py (5 casos: 1 libro → noindex y fuera del sitemap; 2 libros; 1 con texto → indexable; 1 con lanzamiento → indexable; 3 → indexable): pasa.
- test_reading_catalogue_publishers, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas: pasan.

## Pendiente / fallos
- 9 tests de test_reading_publisher_pages.py y test_reading_publisher_texts.py fallan en local también en main sin mis cambios: el worktree no tiene `recomendaciones/index.html` generado (lo hace Actions). Su resultado real lo da la CI.
- No se ha regenerado recomendaciones/ (lo hace Actions); la CI no se ha esperado.
- Sin verificar con el despliegue real que las 21 fichas salen del sitemap.
