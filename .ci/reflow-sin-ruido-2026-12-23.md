# Reflow sin ruido y QA tras desplegar (23/12/2026)

PR: #2748 (paso 1, contrato) → #2758 (paso 2, workflows). Ramas `ci/qa-tras-despliegue-contrato` y `ci/reflow-sin-ruido`.

## Causas del rojo de Sitewide Reflow (20 últimos runs rojos, 22-23/12, gh api)
| Causa | Runs | Tipo |
|---|---|---|
| F.2 resiliencia de texto: `/recomendaciones/audiolibros` y `/kindle` desbordan 293/231 px a 320/390 con el texto al 200 %; `/recomendaciones/pagina/N` con clips=4; portada 14-60 px | casi todos | fallo real de la web (fila pendiente) |
| F.4 foco tapado: portada 390×844, `masthead-sticky` tapa `a.portal-tile__link` | ~10 (shard 0) | fallo real de la web (fila pendiente) |
| target-size: `details.catalogue-details > ul > li > a` de 22-23 px (Fuentes de editoriales, referencias externas) | 23/12 | fallo real, **arreglado** (min-height 24 px) |
| target-size: portada de 0,64 px de alto (imagen diferida) | 1 | fragilidad del check (no tocada) |

Sin timeouts: los shards duran 22-37 min. El ruido era el mismo fallo real repetido en cada push.

## Cambio (por método)
- 58 QA que prueban la web pierden `push`; inventario y `paths` en `config/qa-main.json`.
- `main-qa.yml`: `workflow_run` de «Deploy Pages» (main, success; checkout de `head_sha`) + dispatch. Lanza por
  `workflow_dispatch` solo las QA con `paths` cambiados desde su último run no cancelado. `cada_horas`: reflow, pa11y
  y lighthouse 4 h; recommendations 3 h.
- Concurrencia coalescida en todas (un activo y un pendiente). `inputs.base_sha` sustituye a `github.event.before`.
- materializar espera también en dispatch de main. pulso/ci_tiempos cuentan workflow_dispatch/workflow_run.
- Siguen en push: deploy-pages, generados-main, main-contratos, CodeQL, bypass y los checks offline.
- `content-index-check` y `visual-regression` NO se tocan (alcance de #2741, aún abierta y roja por la regla de dos PR).
- Dos PR por la regla del ADR 0009: la puerta ejecuta `test_ci_arquitectura` de main.

## Ahorro estimado
~1.000 min de runner al día. Reflow pasa de 16 runs al día a 7 como mucho (unos 560 min menos); Pa11y, de 22 a 7 (unos 290 menos); Recommendations, de 23 a 9 (unos 150 menos). El resto se lanza por despliegue en verde (28 al día) en vez de por push (57 al día). Y, sobre todo, Deploy Pages ya no compite con la QA de su propio push. Sin medir aún.

## Verificado en local
- 388 tests verdes (test_workflow_*, test_ci_* salvo test_ci_relevante [PermissionError del tmp de Windows],
  test_main_qa_seleccion, test_esperar_cache_main, test_qa_tras_fusion, test_pulso, test_night_autorepair,
  test_puerta_sin_duplicados, test_release_readiness_cubiertos, 4 de la norma). test_ci_arquitectura de la PR A en
  verde contra main.
- CSS: 11 tests de catálogo verdes; 2 necesitan el HTML generado (no está en el worktree, ADR 0002).
- puerta_previa: 134 contratos (>50), los cubre Actions. Sin actionlint local.

## Pendiente
- Fusionar #2748 antes que #2758 (sin ella, «Arquitectura de CI (test de main)» falla en #2758).
- Primer run real de main-qa tras un despliegue: resumen LANZA/no y dispatch con base_sha.
- Filas en `.ci/pendientes/actions/`: F.2 (audiolibros/kindle/paginación/portada), F.4 (foco en portada), medir a 48 h
  y meter content-index-check y visual-regression en qa-main.json cuando entre #2741.
