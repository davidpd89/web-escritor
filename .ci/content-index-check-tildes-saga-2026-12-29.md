# content-index-check rojo en main: tildes en nombre de colección (29/12/2026)

## Problema
- `Check content indexes` rojo en main desde 08defd946 (run 52386671628) hasta 67399dfe5 (run 52411357932).
- Log: `COPY TILDES: FAILED (1)` — `recomendaciones/libros/pedagogia-del-oprimido-1-biblioteca-clasica-siglo-xxi-9788432320781/index.html:162`:
  «Biblioteca clasica de siglo veintiuno».
- Causa: llegó con la carga del 28/12 (`saga_amazon.nombre` = «BIBLIOTECA CLASICA DE SIGLO VEINTIUNO»). `orden_sagas.nombre_saga`
  solo copiaba tildes de textos en minúscula; el título las tiene en mayúsculas («(BIBLIOTECA CLÁSICA SIGLO XXI)») y se ignoraban.

## Arreglo (por clase, en origen)
- `scripts/orden_sagas.py`: `nombre_saga` toma, palabra a palabra, las tildes que el título/sinopsis ponen aunque estén en mayúsculas,
  cuando no hay versión en minúscula que vote.
- Contrato: `tests/test_orden_sagas.py::NombreDeAmazon::test_toma_las_tildes_del_titulo_aunque_lo_grite` (nombra el slug).
- Fila: `.ci/pendientes/actions/2026-12-29-content-index-check-rojo-28-12-runs-5238.md`.

## Verificado (local)
- Catálogo real: de 9247 libros con `saga_amazon`, solo cambia ese nombre (clasica → clásica).
- Tests de sagas (58), los 4 de antes de push, `puerta_previa.py` (41 contratos, verde; a11y-sr-only y navigation_ux a la CI)
  e `import-reading-sheet.py --check`: verdes.

## Pendiente / enlaces
- PR y run del workflow en la rama: ver salida de la sesión.
