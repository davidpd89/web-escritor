---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **QA pesada (lighthouse, pa11y y reflow) en cada PR.** Gasta runners y alarga la cola."
pr: "#2366"
---
P1 **QA pesada (lighthouse, pa11y y reflow) en cada PR.** Gasta runners y alarga la cola.
  - Arreglo (ADR 0009): esa QA corre en push a main y por la noche, de forma coalescente; la PR solo lleva 4 workflows, con el contrato `test_workflows_pr_exactos`.
  - Tareas: #2366 y después b2-jefe15b (ruleset con copia previa; de 10 a 7 contextos).
  - Verificado 17/12: tests/test_ci_arquitectura.py:93 (test_workflows_pr_exactos, 4 workflows en PR); lighthouse-ci.yml:38-67 sin pull_request, push a main y noche coalescente; ruleset de main con 7 contextos requeridos (rules/branches/main); Lighthouse CI/Pa11y/Reflow verdes en main.
