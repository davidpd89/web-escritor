# Check content indexes rojo en main: «Ver la ficha» genérico (01/01/2027)

## Causa
- Último verde 547d36b08 (run 53079700617); primer rojo f7b26b274 = #3610 «Selecciones con portada…».
- #3610 añadió en `recomendaciones/magia-con-coste/` (3) y `recomendaciones/portal-fantasy-espanol/` (7) un enlace
  `Ver la ficha` a la ficha interna del libro. El título abre Amazon, así que ese era el único enlace interno a la ficha
  y `scripts/check-internal-graph.py` lo da como `[generic-anchor]` (10 ERROR, run 53084543968).
- Ese check solo corre en `content-index-check.yml` (main/schedule), no en la PR: por eso pasó.

## Cambios (rama `fix/rec-ver-ficha-nombre`)
- Las 10 fichas: `Ver la ficha<span class="sr-only"> de <título></span>` (mismo patrón que `ficha_link` del catálogo;
  a la vista no cambia nada).
- `scripts/check-recommendations-evidence.py`: nueva guarda `BARE_FICHA_RE` (enlace interno «Ver (la) ficha» a secas
  dentro de un `rec-item` = error) + 2 casos en `tests/test-check-recommendations-evidence.py`.
- Fila en `.ci/pendientes/actions/2027-01-01-check-content-indexes-rojo-en-main-runs.md`.

## Comprobado (local)
- `check-internal-graph.py`: 0 `generic-anchor` (los `[broken]` locales son por no tener materializado lo generado).
- La guarda encuentra los 7 enlaces del HTML roto de f7b26b274 y 0 en el arreglado.
- `tests/test-check-recommendations-evidence.py` OK; 4 tests «antes de cada push» OK (62 passed).
- `puerta_previa.py`: 33/35 ok; fallan `test-a11y-sr-only-controls-not-tabbable.py` (pide lo generado, 4 GB) y
  `test_materializar_generados.py::test_fuentes_son_el_cierre_de_imports_de_los_builders` (imports de builders
  `entrevista_*`, `lugares_libro`, `tarjetas_compartir` fuera de FUENTES): ninguno lo toca este diff; los corre la CI.

## Pendiente
- Veredicto de la PR y del run despachado de `content-index-check.yml` sobre la rama (lo sigue el jefe).
- Revisar aparte el fallo de `test_materializar_generados` si también sale en main.
- «Contratos en main» rojo al empujar (run 53072456316, 01:57): un job perdió el runner y otro tenía un contrato que intentó salir a la red; nada que ver con este diff, se empujó igual.
