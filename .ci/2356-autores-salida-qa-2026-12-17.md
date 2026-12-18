# PR #2356 (autores y sellos): salida QA y contrato de autores (17/12/2026)

## Cambios
- `qa/autores-sellos-recorrido.mjs`: el informe va por `rutaInforme(process.argv[3], 'autores-sellos-recorrido.json')`
  (qa/lib/salida-qa.mjs); fuera `path.basename`, la lista `['', '.', '..']` y el `mkdir` a mano.
- Merge de `origin/main` en la rama (la rama no tenía `salida-qa.mjs` ni `tests/test_salida_qa_js.py`).
- `scripts/reading_intake_core.py::author_index`: los nombres de ficha del registro pasan por `display_author`.

## Causa del contrato de autores
No era un campo con varias personas: `test_published_catalogue_has_one_person_per_author` compara el catálogo con
`canonical_authors(split_authors(...))`, que sustituye cada firma por la grafía de su ficha en `data/reading-authors.json`
(«Adams.», «osvaldo cibils», «Gema SÁnchez…»). El catálogo ya está presentado con `display_author` (commit b65be8c4df9),
pero el lector del registro del importador daba la grafía de origen. 20 libros divergían. Arreglado en origen (el índice
de fichas del importador); no se tocó `data/`.

## Verificaciones (local, worktree de la rama)
- `tests/test_reading_author_split.py` + `test_reading_carga_autores.py` + `test_reading_nombres_presentados.py` +
  `test_reparar_en_origen.py` + `test_check_reading_data_cobertura.py` + `test_gh_listas.py`: 79 passed, 1 failed.
- `test_published_catalogue_has_one_person_per_author`: pasa. `normalize-reading-authors.py --check`: OK.
- `node --check qa/autores-sellos-recorrido.mjs`: OK.
- `tests/test_salida_qa_js.py`: 2 passed, 2 failed; los 2 fallos solo nombran `compartir-metadatos-browser`,
  `pwa-formularios-recorrido` y `recorrido-listas-tematicas` (los arregla #2409; no tocados). Con #2409 en main pasan.

## Fallos / pendientes
- `test_retired_profiles_point_to_existing_heirs` falla en el worktree (también sin mis cambios): exige
  `recomendaciones/autores/armando-bastida/index.html`, página generada que el worktree no tiene construida. No es de
  esta PR; en CI depende de la construcción previa. No comprobado en CI.
- CI no esperada. Pendiente: que entre #2409 y la rama se actualice contra main.
