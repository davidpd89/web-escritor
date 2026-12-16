# #2350: el controlador arranca por dispatch desde la puerta (2026-12-17)

Problema: `tests/test-workflow-run-solo-main.py` fallaba porque `merge-controller.yml` tenía `workflow_run` sin `branches: [main]` (decisión del jefe: no tocar ese test ni añadirle excepciones).

## Cambios
- `merge-controller.yml`: quitado `workflow_run`; quedan `schedule`, `push: main` y `workflow_dispatch`. Permisos de solo lectura sin cambios.
- `required-merge-gate.yml`: job nuevo `disparar-controlador` (`needs: required-merge-gate`, solo si la puerta acaba en `success` y el evento es `pull_request`). Ejecuta `gh workflow run merge-controller.yml --ref main` con `GITHUB_TOKEN`; sin checkout; `actions: write` solo en ese job (el resto sigue en `actions: read`).
- ADR 0008 (punto 2): describe el disparador real (push + dispatch desde la puerta, sin `workflow_run` ni `pull_request_target`).
- `tests/test_merge_controller.py`: ya no exige `workflow_run`; nuevo test del job de disparo (permisos, comando, sin `uses`).
- `tests/test_workflow_secret_boundaries.py`: entrada nueva en `WRITE_ALLOWED` (el mecanismo previsto, con motivo) para `required-merge-gate.yml / disparar-controlador:actions`. **Decisión a vigilar por el jefe**: es la única escritura de token en un workflow de `pull_request`; el job no ejecuta código de la PR, pero el YAML de la puerta de una PR del propio repo corre en su versión de la rama.

## Doc de GitHub (comprobada)
`docs/actions/.../trigger-a-workflow` (reusable `actions-do-not-trigger-workflows`): los eventos creados con `GITHUB_TOKEN` no crean runs, salvo `workflow_dispatch` y `repository_dispatch`. La API de dispatch exige `actions: write`.

## Verificado en local (worktree ligero `C:/GIT/we-2350`, tras fusionar origin/main)
- pytest: test_merge_controller, test_workflow_secret_boundaries, test_gate_espera, test_workflow_policy, test_puerta_*, test_pr_solo_obligatorios, test_ci_borradores, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas: 99 passed. Más test_workflow*, test_consumo_actions, test_privilegiado_sin_cache: 50 passed.
- `tests/test-workflow-run-solo-main.py` (intacto), test-required-merge-gate-coverage, test-ci-pr-concurrency, test-no-skip-ci-markers, test-ci-required-gates-skip: PASS.

## Pendiente
- Que la CI de la PR confirme (lo sigue el jefe). El disparo real solo se prueba cuando una PR ya lista cierre la puerta en verde con este workflow en main; no se ha ejecutado en Actions.
- Los cuatro `.ci/` ajenos preparados en el índice de `C:/GIT/web-escritor` no se han tocado.
