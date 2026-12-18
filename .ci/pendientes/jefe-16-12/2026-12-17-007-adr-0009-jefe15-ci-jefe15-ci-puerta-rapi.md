---
estado: "[ ]"
prioridad: "normal"
tarea: "ADR 0009 (jefe15, `.ci/jefe15-ci-puerta-rapida-2026-12-16.md`): tras fusionar su PR, `pyt…"
pr: ""
---
ADR 0009 (jefe15, `.ci/jefe15-ci-puerta-rapida-2026-12-16.md`): tras fusionar su PR, `python scripts/ruleset_aplicar.py --aplicar > .ci/ruleset-aplicado-<fecha>.json` (quita lighthouse, pa11y-baseline y reflow-sitewide de los obligatorios); después vaciar `transicion` de `config/checks-requeridos.json` y quitar `pull_request` de esos tres workflows (lo exige `tests/test_ci_arquitectura.py`).
