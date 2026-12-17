# Jefe01: controlador de fusión por push/puerta (2026-12-16)

## Cambios
- merge-controller.yml: disparadores push:[main] y workflow_run de «Required merge gate» (completed), además del cron (ADR 0008 F1).
- tests/test_merge_controller.py: asertos de los dos disparadores y de que siguen sin permisos de escritura.
- Rama jefe/controlador-disparadores rebasada sobre origin/main.

## Comprobado
- pytest test_merge_controller, test_workflow_secret_boundaries, test_reparar_en_origen, test_gh_listas: 56 passed.
- main sin ejecuciones fallidas en «Contratos en main tras fusionar» (cancelados por concurrencia, un success reciente, el último en cola).

## Pendiente
- Ver estado de la PR y fusión (se actualiza abajo si se completa).
- Nota en ADR 0008 y borrado del worktree jefe-ctl tras la fusión.
