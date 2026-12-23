# content-indexes y visual a postmerge (23/12/2026)

Decisión de David (23/12): probar lo fusionado en vez de frenar cada PR ~3 h en la cola de runners (tope 20 jobs).
El jefe ya quitó del ruleset 21661257 los 4 contextos (`content-indexes (catalogo|general|paginas)`,
`Compare against committed baselines`). Esta PR alinea el repo (ADR 0009, `config/checks-requeridos.json`).

## Cambios
- `config/checks-requeridos.json`: `pr.requeridos` = Marcadores, Required merge gate, public-artifact-contract;
  `pr.workflows` = pr-marcadores + required-merge-gate; `suites_ci_plan` = []; `presupuesto_jobs` 19 → 12 (medido: 12);
  content-index-check.yml y visual-regression-qa.yml pasan a `postmerge.workflows`.
- `config/ruleset-esperado.json`: igual que el ruleset vivo (3 contextos, comprobado con `gh api .../rulesets/21661257`).
- `content-index-check.yml` y `visual-regression-qa.yml`: sin `pull_request`; `push: main` + `schedule` nuevo
  (04:07 y 04:27 UTC; el test de ADR 0009 exige pasada nocturna) + `workflow_dispatch`; concurrency coalescente
  (`main`/`noche`, cancel-in-progress false) como lighthouse. content-index (materializa) espera en el environment
  `espera-generados` en push, como lighthouse (CON_ESPERA).
- `required-merge-gate.yml`: los 5 pasos baratos que saltaba en PR porque «ya los hace content-index» vuelven a correr
  en la PR (site shell, HTML safety, sitemap, breadcrumbs, assetsignore; segundos, sin jobs nuevos). release-readiness
  sigue con `--omitir-cubiertos` (los recorridos pesados se repiten tras fusionar).
- Vigilancia: `scripts/main_verde.py` no tiene lista de workflows (solo `main-contratos.yml`; lighthouse/pa11y tampoco
  están). La lista postmerge que vigila el pulso es `config/pulso.json` → añadidos los dos.
- `scripts/ci_plan.py` y `esperar_requeridos.py`: sin cambios (ci_plan ya da suite completa fuera de PR; esperar lee
  la config). release-readiness: solo comentarios.
- Tests actualizados (no borrados): test_ci_arquitectura, test_pr_solo_obligatorios (pasa sin cambios), test_ci_plan
  (helper `indices` con config propia), test_merge_controller (3 contextos), test_puerta_sin_duplicados (reescrito al
  nuevo criterio), test_release_readiness_cubiertos, test_esperar_cache_main, test_workflow_policy,
  test_local_ci_shards (workflow sintético), test-ci-required-gates-skip.

## Punto 6: otros workflows en pull_request
Recorrido YAML de los 111 workflows: solo 4 escuchaban `pull_request`; tras esta PR quedan pr-marcadores y
required-merge-gate (no se tocan). No hay más candidatos a postmerge.

## Verificado (local)
- Tests tocados y relacionados en verde (test_ci_arquitectura, pr_solo_obligatorios, ci_plan, merge_controller,
  puerta_sin_duplicados, release_readiness_cubiertos, esperar_cache_main, workflow_policy, local_ci_shards,
  content_index_grupos, ci_borradores, pulso, ci_fondo, qa_tras_fusion, radar_required_jobs_ruleset,
  timeout_cubre_espera_cache, test_workflow*.py, visual_regression_routes, test-ci-required-gates-skip.py) y los 4
  rápidos de la norma.
- puerta_previa: 186 contratos (>50): la cubre Actions.

## Pendiente
- CI de la PR (no esperada, la sigue el jefe).
- Limpieza opcional: `scripts/publish-radar-refresh.py` REQUIRED_JOBS aún lista content-indexes/Compare (y lighthouse,
  pa11y, reflow desde el 17/12); funciona (los despacha a mano) pero espera checks que ya no son obligatorios.
- No ejecutado: tests/test-ci-content-lane.py (construye el sitio, >10 min en local).
- Primer push a main tras fusionar: confirmar que content-index y visual arrancan y salen verdes.
