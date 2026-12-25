# Check content indexes rojo en main: Atlas con reading-catalogue.css?v=117 (25/12/2026)

## Problema
- `content-index-check.yml` rojo en main desde bb20d47bd (runs 51777462110 y 51777823726). Último verde: 85ca768d4 (run 51769817515).
- Fallaban dos pasos con la misma causa:
  - `build-atlas-pages.py --check`: `FAIL: salida desactualizada: atlas-literario/index.html`
  - `check-asset-versions.py`: `atlas-literario/index.html: reading-catalogue.css?v=117 (expected ?v=118)`

## Causa
- #3080 (bb20d47bd, traducciones con banderas) subió `reading-catalogue.css` a v118 en `scripts/build-atlas-pages.py` (CSS_HUB) y en `scripts/check-asset-versions.py`, pero no regeneró `atlas-literario/index.html`.
- La puerta previa delegó `tests/test-atlas-pages.py` (que sí lo detecta en 2 s) a Actions junto a otros 681 contratos, y content-index-check solo corre tras fusionar (ADR 0009).

## Arreglo (en origen)
- Regenerado `atlas-literario/index.html` con `python scripts/build-atlas-pages.py --data data/atlas/catalogue.json --root .` (solo cambia `?v=117` a `?v=118`).
- Fila nueva en `.ci/pendientes/actions/2026-12-25-puerta-previa-si-cambia-un-generador-p-e.md`: hacer que la puerta corra en local el contrato `--check` de un generador cuando este cambie.

## Verificado en local
- `build-atlas-pages.py --check`: PASS. `check_atlas_release_contract.py`: 0 errores.
- `tests/test-atlas-literario.py`: OK. `tests/test-atlas-pages.py`: 5 de 6. El que falla lo hace porque el sitemap generado no está en el worktree (no es por este cambio).
- Tests de ANTES DE CADA PUSH: 62 pasan.
- `check-asset-versions.py` no se ejecutó en local, porque arranca la materialización del catálogo entero (prohibida en local). La cubre el workflow despachado sobre la rama.

## Pendiente
- Ver en verde el workflow despachado sobre la rama `fix/atlas-css-v118` y la PR con auto-merge (enlaces en la salida de la sesión).
- Arreglo permanente en `scripts/puerta_previa.py` (fila de pendientes).
