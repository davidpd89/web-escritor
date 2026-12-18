# Controlador: rojo sobre base vieja — 2026-12-17

- Rama: `fix/controlador-rojo-viejo-2026-12-17`; worktree `.worktrees/controlador-rojo-viejo`, desde `origin/main` `4a6910320af4a5fad86c963cd2445db88636810e` (#2366 fusionada).
- Cambios: rojo con `behind > 0` → actualizar, motivo «rojo sobre base vieja: revalidar»; rojo con `behind == 0` → apartar en la siguiente pasada. Se conserva una sola acción de avance.
- `leer_ruleset()` consulta `repos/{REPO}/rules/branches/main`: checks y strict de las reglas activas aplicables a main. Simulación cubre ruleset desactivado, otra rama y unión de reglas activas.
- `main-contratos.yml`: `cancel-in-progress: false`, conserva activo y como mucho un pendiente; comentario ADR 0009 actualizado. Nuevo contrato específico; ningún contrato exigía true para este workflow.
- Antes del arreglo: **3 failed, 28 passed, 13 subtests passed**. Fallos reproducidos: rojo viejo apartado; rulesets no aplicables incluidos; run activo cancelable.
- Puerta local: `python -m pytest tests/test_merge_controller.py tests/test_ci_arquitectura.py tests/test_pr_solo_obligatorios.py tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py -q --tb=short` → **78 passed, 33 subtests passed**, 12,85 s. Un `DeprecationWarning` por escape inválido durante análisis AST de `test_gh_listas`.
- Push bloqueado por la condición del encargo: [último run main-contratos 50005813074](https://github.com/davidpd89/web-escritor/actions/runs/50005813074), SHA de base anterior, estaba **queued**, no success. No se espera ni se sondea CI. Sin push, PR ni auto-merge.
- Pendiente en otra sesión: comprobar main success, repetir las seis suites antes del push; crear una sola PR draft, `gh pr ready` y `gh pr merge --auto --squash` (sin admin). Norma corta: al menos 60 s entre último push y ready. Cuerpo de PR con cierre `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
- Incidencias: `git fetch` denegado en sandbox; reejecución elevada correcta. El clasificador rechazó transmitir el payload interno a GPT Instant para redactar; no se envió. Informe local con resultados de ejecución.
- Procesos: sin servicios ni navegadores propios; los servicios del usuario se conservan. Scripts temporales de creación del worktree retirados al finalizar.
- Continuar: «Lee este informe; publica la rama solo con contratos del último main en success, repite puerta y deja única PR ready con auto-merge; termina sin esperar CI».
