# 0005 — En la PR solo corren los checks obligatorios

Estado: Aceptada
Fecha: 2026-12-10
Sustituye a la fase 1 del ADR 0003 (rutas propias en `pull_request`).

## Contexto

- El ADR 0003 dejó en `pull_request` solo las rutas propias de cada QA. Dos días después, el 10/12, una PR
  normal (#2074) seguía lanzando 19 workflows y #2075 lanzó 23. La puerta obligatoria pasó 17 min **en cola**
  detrás de checks «advisory» que no deciden nada.
- Medido del 03/12 al 10/12 (60 PR): mediana 0,9 h hasta fusionar, p90 4,3 h. De los runs de la puerta desde el
  07/12: 101 verdes, 34 rojos y 62 cancelados (31 %). Los cancelados los provocan sobre todo pushes de arreglo de
  cosas que solo se ven en CI.
- Lo obligatorio del ruleset (`main-production-integrity`) ya ocupa ~20 jobs por PR: puerta (9), Pa11y (4),
  reflow (2), content-indexes (3), Lighthouse y regresión visual. Es el cupo entero de runners del plan gratuito.
  Cualquier otro workflow en la PR retrasa la fusión sin poder frenarla.
- Un check no obligatorio en rojo no frena la fusión (#1934): se arregla en main. Correrlo en la PR solo gasta cola.

## Alternativas

- Seguir afinando rutas por workflow (ADR 0003): ya probado dos días; una PR normal seguía lanzando 19-23 workflows.
- Agrupar los 64 workflows en uno con jobs condicionales: menos runs, pero los mismos jobs en cola; descartado.
- Hacer obligatorios más checks: alarga la puerta y no reduce la cola; descartado.

## Decisión

En `pull_request` corren únicamente los workflows con checks del ruleset: `required-merge-gate`,
`content-index-check`, `pa11y-baseline`, `lighthouse-ci`, `sitewide-reflow-qa`, `visual-regression-qa` y
`pr-marcadores`. Los demás (64) pierden `pull_request` y corren:

- en `push` a main con sus filtros de siempre (los que no tenían `push` lo reciben con las rutas que tenían en la PR);
- a mano con `workflow_dispatch` sobre la rama cuando se cambia su propio test (`gh workflow run <wf> --ref <rama>`);
- en su `schedule`, si lo tenían.

El contrato `tests/test_pr_solo_obligatorios.py` impide que un workflow nuevo o editado vuelva a la PR sin estar
en el ruleset.

## Consecuencias

- Una regresión de un check no obligatorio se ve tras fusionar, en main, como ya se trataba. La puerta previa local
  (`scripts/puerta_previa.py`) y los contratos Python de la puerta siguen corriendo antes.
- Para volver atrás un workflow basta con devolverle `pull_request` y añadirlo a la lista del contrato.
- `scripts/check_limite_diff.py` (CI-031) se retira: vigilaba que el límite de 3.000 ficheros de GitHub no saltara
  un workflow con `pull_request.paths`, y en la PR ya no queda ninguno con `paths`.

## Control automático

- `tests/test_pr_solo_obligatorios.py`: todo workflow con `pull_request` debe estar en la lista del ruleset.

## Fuentes

- Runs de `Required merge gate` del 07/12 al 10/12 y PR #2074, #2075 y #2076.
- ADR 0003 (rutas propias en `pull_request`).
