# Revisión de la CI con GPT (High), 17/12/2026

Conversación: https://chatgpt.com/c/6b2388a5-b68c-83ed-aa0e-9d71543909c4. La respuesta íntegra está fuera del repositorio, en `C:\Users\pblac\ia\jefe-gpt-actions-2-resp.txt`.

## Comprobado en origin/main

- **Solo 7 workflows escuchan `pull_request`**, no 74. El 74 salió de un grep textual. Inventario hecho con yaml:
  - Se quedan en la PR: required-merge-gate, content-index-check, pr-marcadores y visual-regression-qa.
  - Salen con el ADR 0009: lighthouse-ci, pa11y-baseline y sitewide-reflow-qa.
  - Conclusión: quitar disparadores casi no ahorra runners.
- **`merge_controller.decidir_pr()` mira el rojo antes que `behind`.** Por eso aparta una PR cuyo rojo viene de un main viejo que ya está reparado.
- **`leer_ruleset()` recorre todos los rulesets**, también los desactivados, en lugar de `rules/branches/main`.
- **`main-contratos.yml` tiene `cancel-in-progress: true`.** El 17/12 se cancelaron 6 validaciones seguidas. El ADR 0009 (punto 2) y el ADR 0010 (línea 114) piden no cancelar.
- **#2366 ya trae el coalescer** de pa11y, reflow y lighthouse. Por eso la tarea jefe20b quedó absorbida.

## Decisiones del jefe

1. **Prioridad: ADR 0008**, con el controlador en modo real y strict después. Es lo único que evita validar sobre bases viejas.
2. **ADR 0010 queda como herramienta de diagnóstico** (`fusion_recalculada.py` y la reproducción de #2396), no como paso de la puerta. Tiene tres agujeros:
   - la carrera entre validación y fusión;
   - tests no tocados que fallan por la combinación de dos PR;
   - el tope de 5 minutos, que no cabe en el job final de la puerta (su timeout es de 5 min).
3. **Orden seguro tras fusionar #2366:**
   1. Copiar el ruleset y aplicar el nuevo (de 10 a 7 contextos) con los productores todavía vivos.
   2. PR de limpieza: quitar pull_request de los 3 workflows pesados, vaciar `transicion` y añadir el contrato `test_workflows_pr_exactos`.
   3. Arreglar el controlador (tarea c2).
   4. Controlador en modo real.
   5. PR de strict.
4. **Métricas por PR**, a partir de la timeline (ready_for_review) y de los jobs por intento: tiempo en borrador, de lista al primer verde, del verde a la fusión, update-branch, reintentos y cancelados. Los valores sin dato quedan como «desconocido», nunca como cero.
5. **SLO añadidos:**
   - De lista a todos los requeridos en verde: p50 ≤25 min y p90 ≤45 min.
   - Del verde a la fusión: p50 ≤5 min y p90 ≤15 min.
6. **actionlint y zizmor** irán dentro de los jobs que ya existen, sin workflow nuevo. Prioridad P2.

## Tareas creadas en la cola

- **c2** (codex): controlador con rojo sobre base vieja, `rules/branches/main` y main-contratos sin cancelar. En espera de #2366.
- **b2-jefe15b**, ampliada: ruleset con copia previa, quitar pull_request, `cancel-in-progress: false` y el contrato `test_workflows_pr_exactos`.
- **e3**, rehecha como herramienta de diagnóstico, sin tocar workflows.

## Hallazgos de la mañana (08:20)

- **Carrera entre push y `gh pr ready` (#2412):**
  - La ejecución de `synchronize`, creada 1 s después y con `draft=true` en el payload, canceló la de `ready_for_review`. La puerta falló con la PR ya lista.
  - Un rerun reutiliza el mismo payload, así que no sirve. La salida fue devolverla a borrador y marcarla lista de nuevo, lo que también quita el auto-merge.
  - Arreglo por método en la tarea **c3**: la puerta consultará el estado vivo de la PR por la API y habrá un contrato que lo exija. Mientras tanto, la norma de los trabajadores pide 60 s entre el último push y `gh pr ready`.
- **#2410 en rojo por base vieja:** la PR iba 1 commit por detrás y falló test_salida_qa_js, que main ya tiene arreglado. Es justo el caso de la tarea c2. Hecho update-branch a mano.

## Pendiente

- Datos de a0m (`.ci/actions-causas-2026-12-17.json`) para la descomposición por etapas.
- **Riesgo de la cola en serie:** a 35 min por candidato salen 1,7 fusiones por hora. Hay que vigilar que la cabeza de la cola no bloquee al resto.
