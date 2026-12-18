---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **El controlador lee rulesets desactivados.** `leer_ruleset()` los recorre todos."
pr: ""
---
P1 **El controlador lee rulesets desactivados.** `leer_ruleset()` los recorre todos.
  - Arreglo: leer `rules/branches/main`, con test. Tarea: c2.
  - Verificado 17/12: scripts/merge_controller.py:151 lee repos/.../rules/branches/main; test tests/test_merge_controller.py:93-98 (desactivado y otra rama ignorados); Controlador de fusión en modo real verde, run 50153370907.
