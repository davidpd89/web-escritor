# b6 — Enlazar libros cuyo sello ya tiene ficha (16/12/2026)

**Cambios**
- `reading_intake_publishers.py`: `linkable_publisher` y `resolve_publishers(..., include_existing=True)`: todo sello con `publish`, nombre y slug se puede enlazar, sea cual sea su modelo. `relevant_publisher` queda igual (decide qué se busca/crea).
- `reading_intake_pipeline.py` (enlace del sello) y `catalogo_amazon.aplicar` (`publisher_for`) usan la lista enlazable; la búsqueda sigue con `allowed`.
- Test: `test_existing_publisher_page_is_linkable_whatever_its_model` y `test_real_registry_links_every_published_publisher`.
- `.ci/PENDIENTES.md`: decisión tomada, mínimo de autores se queda en 2 (~19.000 fichas finas, peor SEO y más peso).

**Verificado (local)**: 247 tests pasan (publishers, enrichment, catalogo_amazon, reading_intake, reparar_en_origen, cobertura, gh_listas).

**Pendiente**
- CI de la PR y auto-merge.
- Los 102 libros ya publicados sin enlace (Amarante 49, Épeiron 42, Letra R 8, Vanadis 3): el arreglo cubre las cargas nuevas; si ningún paso relinka libros ya existentes, hará falta reparación en origen aparte. No comprobado; no se parchea a mano.
- #2368 sigue abierta; no comparte ficheros con esta PR.

**Prompt para seguir**: «Tras la PR b6 (enlazar sellos existentes), comprueba si la carga relinka los 102 libros ya publicados con sello en directorio; si no, añade la reparación en origen con test.»
