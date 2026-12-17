---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **QA pesada (lighthouse, pa11y y reflow) en cada PR.** Gasta runners y alarga la cola."
pr: "#2366"
---
P1 **QA pesada (lighthouse, pa11y y reflow) en cada PR.** Gasta runners y alarga la cola.
  - Arreglo (ADR 0009): esa QA corre en push a main y por la noche, de forma coalescente; la PR solo lleva 4 workflows, con el contrato `test_workflows_pr_exactos`.
  - Tareas: #2366 y después b2-jefe15b (ruleset con copia previa; de 10 a 7 contextos).
