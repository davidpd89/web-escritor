---
estado: "[ ]"
prioridad: "normal"
tarea: "Arquitectura de CI (test de main) roja en 18 ramas distintas (21/12 22:59 → 23/12 20:44): 13 jobs declarados frente a presupuesto 12 (ADR 0009)"
pr: ""
---
Arquitectura de CI (test de main) roja en 18 ramas distintas, 19 runs (21/12 22:59 → 23/12 20:44; job 158933513283): «13 jobs declarados en la PR; presupuesto 12».
  - Causa de clase: el test de main se compara con los workflows de la rama (base vieja); al bajar el presupuesto o añadir un job en main, toda PR con base anterior sale roja hasta rebasarse.
  - Arreglo permanente propuesto: correr test_ci_arquitectura sobre el commit de fusión (refs/pull/N/merge) en vez de la cabeza de la rama, o que el cambio de presupuesto vaya en el mismo commit que el workflow. Cambio de workflow: jefe (ADR 0008).
  - 24/12: sigue abierta; cambio de workflow pendiente del jefe (ADR 0008).
