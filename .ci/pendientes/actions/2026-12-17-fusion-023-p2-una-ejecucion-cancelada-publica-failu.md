---
estado: "[ ]"
prioridad: "normal"
tarea: "P2 **Una ejecución cancelada publica FAILURE** (#2415, run 49998752130, 17/12 07:13Z): la…"
pr: "#2415, #2412"
---
P2 **Una ejecución cancelada publica FAILURE** (#2415, run 49998752130, 17/12 07:13Z): la concurrency cancela la ejecución vieja, pero el job final tiene `if: always()`, corre con PREVIA=cancelled y deja un rojo falso en el rollup hasta que termina la nueva. Confunde a vigías y controlador. Pasa lo mismo en content-index-check («Todos los grupos en verde», #2412, run 49995799575).
  - Medido el 17/12 a las 07:32Z: 40 ejecuciones en cola y 8 en curso. El reemplazo de #2412 llevaba 14 min en cola, porque cada PR lanza pa11y, reflow y lighthouse (fila «QA pesada en cada PR»).
  - Arreglo: `if: !cancelled()` en los jobs agregadores y contrato `test_job_final_no_falla_al_cancelar`. Tarea: c4, en espera de c3 porque toca el mismo workflow.
  - Falta: .github/workflows/content-index-check.yml:300 sigue con if: always() y no existe test_job_final_no_falla_al_cancelar en tests/; cambiar a !cancelled() y añadir el contrato (tarea c4).
