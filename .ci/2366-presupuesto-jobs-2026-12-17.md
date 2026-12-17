# #2366: presupuesto de jobs de la PR (17/12/2026)

**Fallo:** run 49963399283, `test_presupuesto_de_jobs_de_la_pr`: 22 jobs declarados, presupuesto 21.

**Causa:** el job nuevo es `disparar-controlador` en `required-merge-gate.yml` (#2350, ADR 0008 F1): lanza
`merge-controller.yml` en main por `workflow_dispatch` al cerrar la puerta en verde. Los otros tres workflows de la PR
no cambian de jobs (content-index-check 4, pr-marcadores 1, visual-regression-qa 3, puerta 14).

**Decisión:** no se pliega en otro job. Necesita `needs: required-merge-gate` (el controlador debe ver la puerta ya
cerrada) y es el único job con `actions: write`, aislado por `tests/test_merge_controller.py` y
`tests/test_workflow_secret_boundaries.py`. Moverlo a main/noche anula su función (avisar al controlador al ponerse
verde una PR). Se sube `pr.presupuesto_jobs` 21 → 22 en `config/checks-requeridos.json` (el test lo lee de ahí) y se
anota en el ADR 0009 (nota 17/12).

**Cambios:** merge de origin/main sin rebase ni force-push; config + ADR 0009.

**Comprobado en local:** test_ci_arquitectura, test_merge_controller, test_workflow_secret_boundaries,
test-workflow-run-solo-main, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas: verdes.

**Pendiente:** CI remota de #2366 tras el push (la sigue el jefe); auto-merge ya activo según `gh pr view`.
