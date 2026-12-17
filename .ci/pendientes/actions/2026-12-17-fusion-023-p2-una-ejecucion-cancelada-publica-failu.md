---
estado: "[ ]"
prioridad: "normal"
tarea: "P2 **Una ejecución cancelada publica FAILURE** (#2415, run 49998752130, 17/12 07:13Z): la…"
pr: "#2415, #2412"
---
P2 **Una ejecución cancelada publica FAILURE** (#2415, run 49998752130, 17/12 07:13Z): la concurrency cancela la ejecución vieja, pero el job final tiene `if: always()`, corre con PREVIA=cancelled y deja un rojo falso en el rollup hasta que termina la nueva. Confunde a vigías y controlador. Pasa lo mismo en content-index-check («Todos los grupos en verde», #2412, run 49995799575).
  - Medido el 17/12 a las 07:32Z: 40 ejecuciones en cola y 8 en curso. El reemplazo de #2412 llevaba 14 min en cola, porque cada PR lanza pa11y, reflow y lighthouse (fila «QA pesada en cada PR»).
  - Arreglo c4: `if: ${{ !cancelled() }}` en `required-merge-gate` y `content-indexes`; contrato YAML `test_job_final_no_falla_al_cancelar` para todos los workflows de PR. c3 (#2419) ya fusionada. [Informe](../../puerta-cancelada-2026-12-17.md). Pendiente fusión y verificación real; no marcar resuelto todavía.
