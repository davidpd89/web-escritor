# Radar clock: el refresco ya no espera a su CI (17/12/2026)

Tarea del jefe, dentro del ADR 0009 (menos runners ocupados). Origen: fila 49832628725 de `.ci/actions-runs-colgados-2026-12-16.md`
(«Refresh radar clock outputs» ocupó 1 runner 3 h 09 min esperando la CI de su propia PR y dejó #2397 y #2408 sin fusionar).

## Cambios
- `.github/workflows/radar-clock-refresh.yml`: el único job (`refresh`, sin jobs nuevos) regenera, cierra las PR del radar
  que sigan abiertas, empuja la rama, abre la PR **con el token de la App** y activa `gh pr merge --auto --squash`; y termina.
  Quitados: la llamada a `publish-radar-refresh.py` (espera/sondeo de CI, estados a mano, merge y despacho de Pages),
  el relanzamiento por código 75, `PUBLICAR_HASTA`, y los permisos `actions: write` y `statuses: write`.
  `concurrency`: `cancel-in-progress: true`. `timeout-minutes`: 110 → 30.
- `scripts/radar_abrir_pr.py` (nuevo): comprueba la App ANTES de empujar (sin App falla sin tocar nada: una PR abierta con
  GITHUB_TOKEN no lanza CI y el auto-merge no llegaría), empuja con `push_rama.py`, abre la PR y activa el auto-merge
  (3 intentos). Sin `--admin`.
- `scripts/radar_pr_guard.py`: con `--supersede-stale` cierra las PR `automation/radar-clock-*` de **cualquier día**
  (antes solo las de hoy), porque ahora toda PR abierta es de una ejecución terminada.
- Tests: nuevo `tests/test_radar_abrir_pr.py`; ajustados `test-radar-pr-guard.py`, `test-radar-publication.py`,
  `test_radar_stale_relanza.py`, `test_gh_listas.py` (ventana muerta), `test_publicar_limite_job.py` (el radar ya no publica
  con esperas: mínimo 2 workflows). `test_ci_arquitectura.py` no existe en origin/main; no hay contrato que tocar.
- `publish-radar-refresh.py` NO se toca: sigue siéndolo de la carga de libros y del atlas.

## Verificaciones (local, antes de empujar)
- pytest: `test_radar_abrir_pr`, `test_radar_stale_relanza`, `test_gh_listas`, `test_publicar_limite_job`,
  `test_materializar_generados`, `test_site_clock_window`, `test_workflow_*`, `test_presupuesto_sitio`,
  los tres de ANTES DE CADA PUSH (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`): verdes.
- `tests/test-radar-pr-guard.py`, `test-radar-publication.py`, `test-radar-refresh-schedule.py`,
  `test-ci-pr-concurrency.py`, `test-publish-app-token.py`: PASS.
- «Contratos en main tras fusionar» del último main (e2d8715651d): success al empezar.

## NO comprobado (pendiente)
- Una ejecución real del workflow: ni el token de la App en este job, ni que `gh pr merge --auto` quede activado, ni que la CI
  `pull_request` arranque sobre la PR abierta con la App. Hay que mirar la primera ejecución con cambios tras fusionar.
- Que el push a main que produce el auto-merge dispare `deploy-pages.yml`. Antes el job lo despachaba a mano tras fusionar;
  ahora se confía en el evento `push` (la fusión la hace la App, no GITHUB_TOKEN) y en el cron 00:05 de Madrid de deploy-pages.
  Si no despliega, hay que verlo en la primera fusión del radar.
- Si main avanza con la PR abierta, ya no hay relanzamiento por StaleMerge: la actualiza el controlador de fusión (ADR 0008)
  o la sustituye la siguiente regeneración.
- Las PR viejas #2397 y #2408 no se han cerrado a mano: las cerrará la próxima ejecución del radar con cambios.

## Procesos
Ninguno temporal abierto (sin navegador). Worktree `C:\GIT\we-radar-partir`, rama `ci/radar-clock-partir`.
