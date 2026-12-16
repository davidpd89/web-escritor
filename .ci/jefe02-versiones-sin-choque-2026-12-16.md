# jefe02 — versiones sin choque (16/12/2026)

## Causa raíz
El `?v=N` del repo se subía (a mano o con regenerar-pr.yml → `regenerar_pr.py`, al ver el hash del candado
`asset-version-hashes.json` distinto) en TRACKED_ASSETS, páginas, builders y candado. Dos PR sobre el mismo asset
pasaban ambas a N+1 en las mismas líneas: al fusionar una, la otra quedaba DIRTY (#2334 → #2336, #2347).
El dist ya publica `?v=<huella>` desde #2084 (ADR 0006 fase 1), así que el número del repo no aporta caché.

## Decisión
Fase 2 del ADR 0006: congelar el contador. Un hash en el repo no sirve (cada edición reescribe todas las
referencias y dos PR dan hashes distintos); un merge driver tampoco (GitHub no lo ejecuta).
- `check-asset-versions.py`: sin `check_hashes`; `--update-hashes` es no-op.
- `regenerar_pr.py`: ya no sube versiones.
- `build-public-dist.py`: fallo de huella = error (antes aviso).
- ADR 0006 actualizado. Test nuevo `tests/test_versiones_sin_choque.py` (3 tests; fallan con los scripts de main, pasan ahora).

## Comprobado
- 102 tests pasan: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, regenerar_pr, bump ligero, check raíz/rápido, huella, rebase_regenerando, nuevo.
- `check-asset-versions.py --solo-versionado` OK.
- Fallan en local 2 (`test_check_asset_versions_raiz`, `test_builders_versiones_vigentes`) por falta de páginas generadas en worktree ligero (`materializar_generados --asegurar`): pendiente de CI.

## Pendiente
- PR del arreglo: CI y fusión. Desatascar #2336 y #2347 (no se ha hecho aún; tras fusionar este arreglo basta merge de main y quedarse con la versión de main, sin renumerar).
- Retirar `asset-version-hashes.json`, bump manual, contrato del dist y service worker (ADR).
- Mirar el rojo de content-indexes de #2347.
- Worktree `.worktrees/jefe02` conservado (PR sin fusionar). `scripts/worktrees.py` no existe en el main local (desactualizado); se usó la copia de origin/main con WEB_ESCRITOR_REPO.

## Continuación (16/12, sesión 2)
- #2353: sin ningún check en `failure` en 0360bea18ec (comprobado con `gh run list --commit`); la cola de CI sigue saturada y los obligatorios (content-indexes, pa11y, reflow, public-artifact-contract, merge gate) seguían pendientes tras 18 min de espera con `esperar_requeridos.py`. NO está fusionada: pendiente.
- #2347 (samuel93): la colisión real era doble: `asset-version-hashes.json` en conflicto (solo el sha256) y `reading-catalogue.js` ya en `?v=95` en main por otra PR (ef7fe2d) con contenido distinto, así que `check-asset-versions --solo-versionado` fallaba. Arreglo: merge de origin/main, `bump-asset-version.py reading-catalogue.js 96` (3 referencias), commit 8456bec6fbc empujado. Ahora BLOCKED (antes DIRTY). Tests locales OK (41 + test-novedades-ultimos-30-dias). Esta colisión es la clase que #2353 elimina.
- content-indexes de #2347: la ejecución sobre 8456bec (run 49750001969) seguía pendiente; no se puede decir si el rojo era real. Pendiente de ver el resultado y, si falla, regenerar con el `build-*.py --check` que indique el log.
- #2336: estado UNKNOWN en la última consulta (antes BLOCKED); sin tocar.
- Worktree `.worktrees/jefe02` conservado (#2353 sin fusionar).
