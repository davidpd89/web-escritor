# jefe07 · jobs por PR (16/12/2026)

## Medido (71 pushes de PR, 43 ramas, 15/12 18:40 → 16/12 08:23; 2.222 jobs)

| Workflow | Jobs/push | Min de job | Espera media en cola | Notas |
|---|---|---|---|---|
| Required merge gate | 14,1 | 2.836 (34 %) | 21,7 min | siempre corre; 45 % de sus contratos acaban cancelados |
| Sitewide Reflow QA | 5,8 | 1.963 (24 %) | 17,6 min | corrió en 42 de 71 pushes; 3 shards de ~13 min |
| Pa11y | 5,0 | 1.373 (16 %) | 19,8 min | 32 de 71 |
| Check content indexes | 6,0 | 1.218 (15 %) | 20,0 min | `general` siempre + catalogo (10,7 min) + paginas (7,1) |
| Lighthouse CI | 2,4 | 601 | 11,8 min | 19 jobs saltados |
| Visual regression | 3,5 | 237 | 8,6 min | 89 saltados |
| Marcadores de salto de CI | 1,1 | 110 | 13,0 min | |

Total: 37 jobs por push (32 sin contar saltados). 22 PR abiertas, todas no borrador.
Aviso de método: los minutos de jobs cancelados incluyen la espera en cola (GitHub fija `started_at` al encolar), así
que el 29 % «cancelado» (2.404 min) sobreestima el gasto real de runner.

## Útil (plan de CI aplicado a los ficheros reales de las últimas 30 PR de trabajadores)

reflow 24/30 (80 %) · pa11y 20/30 (67 %) · lighthouse 13/30 (43 %) · visual 13/30 (43 %) · indices 30/30 (siempre `general`).
El ámbito por rutas ya estaba muy afinado; lo que quedaba era una lista de ignorados incompleta. Falsos positivos
hallados: `config/lecciones.json` (lo toca toda PR que sigue causa-raiz), `qa/*.py` (QA en Python; el reflow corre
`qa/*.mjs`) y `.claude/`: 4 de 30 PR arrancaban reflow (3 shards) y los grupos catalogo+paginas de contenidos sin
tocar nada que midan.

## Decisión

El ahorro de rutas ya estaba casi agotado (ADR 0008: 1,1 %), así que se aplicó solo lo medido y de riesgo nulo:
`qa/*.py`, `.claude/`, `.agents/` y seis ficheros `config/*.json` de herramientas pasan a ser «no servidos» en el
selector de reflow (`scripts/ci-select-reflow.py`) y en `INDICES_NO_PUBLICADO` (`scripts/ci_plan.py`). Siguen siendo
relevantes `config/reading-moods.json` y el resto de config no listada (fallo hacia lo seguro). Los checks
obligatorios siguen publicando estado (el plan los salta con el mismo nombre; el agregador ya acepta ese salto).

Estimación: 13 % de las PR evitan ~3 runners de reflow (~40 min) y ~18 min de índices ⇒ ~7 % menos minutos por push.
Es un ahorro modesto: no resuelve el atasco por sí solo.

No se hizo (descartado con motivo): ya existen cancelación por PR, borrador sin CI pesada (F2) y ningún workflow
escucha `push` y `pull_request` a la vez; fundir los 5 `plan` en uno exige unir 5 workflows (cambio grande);
saltar partes de la puerta por impacto lo veta el ADR 0008 hasta tener paridad en sombra de 200 casos.

## Comprobado / pendiente

- Comprobado en local: `tests/test-ci-select-reflow.py`, `tests/test_ci_plan.py`, `tests/test_ci_reflow_rotation.py`,
  `tests/test_workflow_secret_boundaries.py`, `tests/test_reparar_en_origen.py`, `tests/test_gh_listas.py` (77 pasan).
- Pendiente: CI de la PR y fusión (auto-merge pedido); medir en 7 días el efecto real.

## Siguiente reducción recomendada

1. Activar el controlador de fusión en serie (ADR 0008 pieza 2): el atasco es de procesador compartido (22 PR a la
   vez, todas a medias). Una a una terminarían antes y se cancelarían menos.
2. Quitar saltos de cola: `rotation` (reflow) no hace falta en PR (cursor = `run_number`) y `orden` puede ir dentro de
   `construir`; unos 2 jobs y 1 salto de cola menos por push.
3. Un único workflow `ci-pr` con un solo `plan` en vez de 5 (−4 runners y −1 salto por push).
