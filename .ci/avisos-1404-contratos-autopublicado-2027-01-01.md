# Avisos lote 20270101-1404: contratos del catálogo en rojo (01/01/2027)

**Causa:** desde #3625 la web pinta «Autopublicado» (sin enlace) en 935 libros, pero cuatro contratos comparaban con el sello guardado:
- `test_reading_card_contract` (827 «enlace a la editorial»), `test_reading_llms_index` (886 «falta en la entrada»), `test-release-calendar-cross-parity` («Autopublicado» ≠ «Mascarón de Proa»).
- Aparte, `campos_ficha_amazon._clave` no quitaba tildes: «Antonio Juárez Chicote» salía de `illustrator` de su propio libro (autor guardado sin tilde); el contrato JSON-LD sí las quita.

**Arreglo:** los tres contratos pasan los libros por `reading_autopublicado.rotular` como la web; `_clave` ignora tildes (test en `test_amazon_ficha_completa`).

**Comprobado:** pruebas ligeras de la puerta en verde (117); con los datos, 935 rotulados, el libro 9788410065321 sin `illustrator` y el calendario con «Autopublicado».
**Pendiente:** los contratos completos (necesitan las páginas generadas) los pasa Actions; la ficha de 9788410065321 cambia al regenerar los artefactos.
