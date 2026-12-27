# Check content indexes: tildes en entradillas de autor (27/12/2026, continuación)

Continuación de `.ci/content-index-check-rojo-2026-12-27.md` (sesión anterior parada por el vigilante esperando un run).

## Estado al retomar

- PR #3338 (`fix/atlas-enlaces-autopublicados`: Atlas y `?v=`) ya **fusionada** por auto-merge.
- Su run en la rama (52166035697) y el último de main (52168864370, 387cc7cd7): catalogo y general en verde,
  **paginas en rojo** por `check-copy-tildes.py`: `COPY TILDES: FAILED (2)`.
  - `recomendaciones/autores/hilaire-belloc`: «escritor ingles»
  - `recomendaciones/autores/jacobo-benigno-bossuet`: «clerigo frances»
- Origen: `wikidata_descripcion` de `data/reading-authors.json` (entró con la carga #3331, c750cfb07). Wikidata trae
  esas descripciones sin tilde y `author_lead` las pegaba tal cual en la entradilla.

## Cambios (rama `fix/tildes-bios-autores`)

- `scripts/build-reading-catalogue.py` `author_lead`: la descripción pasa por `copy_tildes.repair_prose` (como el
  resto de la prosa del builder); si no es reparable se usa la frase de géneros. Cubre toda la clase, no solo dos casos.
- `data/reading-authors.json`: «escritor inglés» y «clérigo francés» (el dato también, «clérigo» no está en la lista
  del comprobador).
- `tests/test_reading_author_page.py`: contrato «escritor ingles» → «escritor inglés».
- `tests/test_ficha_gratis_o_pdf.py`: la aserción pide «Con Kindle+ (antes Kindle Unlimited)…», el texto que puso
  #3321 (2e1bec0fb) sin actualizar el test; tenía rojo «Contratos en main» (run 52155694716). Comprobado en local: OK.
- Fila `.ci/pendientes/actions/2026-12-27-check-content-indexes-rojo-27-12-runs-52.md` actualizada (estado ~).

## Verificado en local

- `test_reading_author_page.py` 22 ok; los cuatro de «antes de cada push» 62 ok.
- `puerta_previa.py`: 26 de 27 ok; falla `test-a11y-sr-only-controls-not-tabbable.py` porque en local faltan las
  páginas generadas (4 GB). La cubre Actions; no tiene que ver con el cambio.

## Pendiente

- Ver en verde `content-index-check.yml` despachado sobre la rama (URL en la salida del trabajador; el seguimiento lo
  hace el jefe según la norma corta).
- Otro rojo de «Contratos en main» (run 52155694716) que NO se toca aquí: `test-ci-content-lane.py` dice
  «data/reading-pantalla.json es contenido para el publicador pero ningún glob lo excluye» (fichero nuevo de #3321).
  El arreglo es añadirlo a `CONTENT_GLOBS` de `scripts/ci_content_lane.py` y a los `paths-ignore` de los workflows
  excluidos (la norma prohíbe cambiar workflows en esta tarea): tarea aparte.
- Clase abierta de la sesión anterior: la carga no regenera `atlas-literario/` tras retirar libros.
