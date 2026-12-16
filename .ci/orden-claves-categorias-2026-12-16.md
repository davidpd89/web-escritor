# Orden de claves del catálogo, forma canónica única (jefe19, 2026-12-16)

**Causa:** `reading_catalogue_store.save` solo ordenaba claves con `sort_keys=True`; unos escritores lo pasaban (ingesta, catalogo_amazon, editoriales_desde_libros, backfill, source_recovery) y otros no. Mismo contenido, bytes distintos: cada PR de datos reordenaba miles de líneas (12.097/53.740 relaciones sin ordenar).

**Cambio:** `dumps` ordena siempre; `save()` ya no tiene `sort_keys`; quitado de los 5 llamantes. Un único reordenado de datos: `libro-categorias.json` (+ `meta.json`); los trozos de `libros/` ya estaban ordenados. Lección `catalogo-forma-canonica-unica` en `config/lecciones.json`.

**Comprobado:** test `test_forma_canonica_unica_sin_importar_el_orden_de_claves` falla antes y pasa después; `test_reading_catalogue_store`, `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas` (52 ok); tests de intake, catalogo_amazon, editoriales_desde_libros, backfill, source_recovery y determinismo (179 ok).

**Pendiente:** CI de la PR; PR de datos del bot abiertas pueden tener conflicto en libro-categorias.json (regenerar con el nuevo orden, no a mano). Tests que necesitan el sitio construido no se ejecutaron en local.
