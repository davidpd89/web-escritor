# regenerar-pr: conflicto solo de formato en JSON de datos (18/12/2026)

## Problema medido
- regenerar-pr.yml, run 50218510449, PR #2450 (automation/reading-catalogue-textos-2026-12-18-001050):
  «Conflictos que no son generados: data/reading-catalogue/libro-categorias.json».
- Desde la base 0a8f861950 main solo cambió el FORMATO del fichero (#2375, forma canónica con claves ordenadas);
  la PR cambia contenido con el formato viejo. Toda migración de formato deja así a cada PR de datos abierta.

## Cambio (método)
- `scripts/rebase-regenerando.py`: `solo_formato(base, main, rama)` para `data/**/*.json` en conflicto (rebase y
  merge, vía `resolver_versiones`). Compara cada lado con la base tras normalizar con `catalogue_store.dumps`:
  - rama = base (o = main) en contenido → main tal cual;
  - main = base en contenido → contenido de la rama escrito con el escritor que reproduce main byte a byte
    (el canónico primero; respeta CRLF); si ninguno lo reproduce → sigue siendo conflicto;
  - los dos cambian contenido → conflicto real (comportamiento anterior).
- `tests/test_rebase_regenerando.py`: `ConflictoSoloFormatoTest` con tres JSON de ejemplo (rebase y merge reales en
  git, contenido vs contenido → aborta, contrato unitario de `solo_formato`).
- Fila: `.ci/pendientes/actions/2026-12-18-regenerar-pr-conflicto-solo-de-formato-j.md`.

## Verificado (local)
- `tests/test_rebase_regenerando.py`: 33 passed, 1 skipped.
- Puerta fija (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 54 passed.
- test_regenerar_pr, test_scripts_sin_salida_al_importar, test_reading_publish_paths: 16 passed.
- Caso real: blobs de libro-categorias.json (base 0a8f861950, origin/main, rama de #2450) → `solo_formato`
  resuelve; el resultado es el contenido de la rama en forma canónica (`catalogue_store.dumps`).
- `puerta_previa.py --lista`: 69 contratos (>50) → la cubre Actions.

## Pendiente
- CI de la PR y fusión (auto-merge squash).
- Tras fusionar: `gh workflow run regenerar-pr.yml -f pr=2450` si #2450 sigue abierta y DIRTY, y comprobar que pasa
  el rebase. Después marcar la fila [x] con `pendientes_indice.py --estado`.
