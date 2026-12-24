# Conciliar `.ci/pendientes/actions/` con el estado real (24/12/2026)

Base: origin/main 0cba2d4 (24/12 ~02:20 UTC). Pruebas: `gh run list -b main --created >=2026-12-21` (1.000 runs + consultas por workflow),
`git grep` en origin/main, logs `--log-failed` de los rojos actuales. Regla: una fila de Actions se cierra solo si su fallo no se repite en main en los últimos 3 días.

Resultado: 67 filas → **53 cerradas** (borradas; 4 de ellas eran notas fusionadas en fusion-001), **13 abiertas** con nota del 24/12, **2 nuevas**. Ninguna depende de David.

## Cerradas (borradas)

| Fila | Prueba |
|---|---|
| 17-b6 | bugs-web-nocturno 3/3 schedule verdes en main 21-23/12 (último 51332931869); ubuntu-24.04 en el workflow |
| 17-b7b | Math.round(scrollY) en qa/reading-catalogue-browser.mjs; sin fallo por scrollY en el último Recommendations QA (51469231375) |
| 17-b9 | test_published_cards_show_every_current_discount no está entre los rojos de main-contratos 51483739949 |
| 17-espera-de-runner / fusion-019 (duplicadas) | contrato de tope en tests/test_ci_arquitectura.py; puerta real 51323123621 con 11 jobs |
| fusion-005, 006, 015, 028 | no aplican: controlador solo con etiqueta, auto-merge nativo (decisión ya tomada, #2762); código en scripts/merge_controller.py |
| fusion-007 | `rules/branches/main` en merge_controller.py |
| fusion-008 | main-contratos.yml `cancel-in-progress: false`; los 31 cancelados de 3 días son pendientes sustituidos, no el activo |
| fusion-009 | obsoleta: PR se abren listas (normativa 23/12); ci-plan consulta estado vivo |
| fusion-010 | Lighthouse solo push/noche; test_workflows_pr_exactos |
| fusion-011 | Check content indexes: 45 verdes, 0 rojos en main en 3 días |
| fusion-012 | radar-clock-refresh 12/12 schedule verdes en 3 días |
| fusion-013 | scripts/metricas_pr.py en main |
| fusion-014 | scripts/fusion_recalculada.py en main |
| fusion-016 | zizmor en higiene-repo.yml; Higiene verde (51420642733) |
| fusion-020 | cerrada con datos (metricas_pr 23/12: creación→fusión 8,9 min) |
| fusion-021 | racha_main en pulso.py; el pulso avisa rachas (51306649607) |
| fusion-022 | pulso en empleados-latido.yml: 14 schedule verdes en 3 días |
| fusion-023 | descartada a propósito (#2439 cerrada; `always()` necesario) |
| fusion-029 | `PASS catalogue-pagination-shareable-url` en 51469231375 (24/12) |
| fusion-002, 003, 004, 018 | notas fusionadas en fusion-001 |
| 17-p1 | Precios Amazon 3/3 schedule verdes 21-23/12 (51332852370); barrido_vencido en main |
| 17-pendientes-md-unico / pr-dirty (duplicadas) | pendientes_indice.py en main; PR concurrentes sin DIRTY |
| 17-pp1, 18-puerta-previa | umbral y recorte en scripts/puerta_previa.py de main |
| 17-pr-2429 | test_git_rutas_nul / fusion_recalculada en main, no en rojos actuales |
| 17-pulso-parado | secreto PULSO_NTFY_TOPIC creado; latido verde (51459461958) |
| 17-reading-failure-resilience, 18-p1-reading-failure, 18-r1 | firma «Price filtering excludes editions…» no se repite; verde 51310903464 (el rojo 51324675811 es otra firma → fila nueva) |
| 17-recommendations-enlace-autor | sin fallo de 23,78 px en 51469231375 |
| 17-tasklist, 17-x1 | salida_windows.py y cerrojo_build_pesado.py en main |
| 18-2375, 18-2421, 18-buscador, 18-q1 | PR fusionadas (#2375, #2421, #2383, #2459) |
| 18-controlador-veto | `no-fusionar` en merge_controller.py |
| 18-radar | Post-deploy deep audit sin rojo en 3 días (último completado verde 51297690354) |
| 18-regenerar | solo_formato en main; los rojos de 3 días son push «stale info» o PR cerrada, no conflicto de formato |
| 23-actions-saturado | content-index verde, IndexNow 16 verdes |
| 23-backlog-p2 | #2761 fusionada; ninguno de sus tests en rojos actuales |
| 23-catalogo-1000 | 51449157102 verde en main |
| 23-contrato-render-hub | test_validate_fija_route_ages no está entre los rojos |
| 23-cron-deploy | cron `17,47` en deploy-pages.yml; runs schedule en main (21:22 verde, 01:58, 02:19) |
| 23-npm | npm supply-chain watch verde 51456941615 |

## Abiertas (nota 24/12 en cada fichero)

| Fila | Estado |
|---|---|
| 17-d3 | sin caso rojo→verde con PR de datos roja (main-contratos rojo) |
| fusion-001 | nota/regla (con 002-004 y 018 dentro) |
| fusion-017 | pr_dirty en main, sin aviso real aún |
| 23-qa-catalogo-7-rojos | Recommendations QA rojo 51469231375: filter-matrix, ratings-trust, user-profiles rc=124 |
| 23-visual-regression | 14 rojos el 23/12 (en ventana de 3 días); guardia sin probar con PR de CSS |
| 24-arquitectura-ci | cambio de workflow: jefe |
| 24-carga-main-contratos-viejo | carga 51472105310 parada por main rojo; falta «Main sin comprobar» real |
| 24-contratos-en-main-rojo | **sigue rojo** tras #2838: 7 contratos en 51483739949 (comparador ×3, catalogue_index, sheet_import_smoke, materializar_generados, dia_despliegue) |
| 24-contratos-python-atlas | #2848 fusionada 02:13; el último run (sin #2848) aún 437 s |
| 24-medir-actions | --desde-datos en main; falta uso real |
| 24-minutos-cancelados | sin medición del motivo |
| 24-noche-sin-carga | noche sin terminar; intake rojas por main rojo |
| 24-rojos-en-main | Recommendations rojo; Sitewide Reflow sin run completado desde 23/12 |

## Nuevas

- `2026-12-24-catalogue-failure-resilience-advisory-ro.md`: firma nueva «Enhanced search uses the complete real catalogue» (51324675811).
- `2026-12-24-post-deploy-deep-audit-sin-ningun-run-co.md`: ningún run completado desde 23/12 09:26.

## Lista de David

Ninguna fila depende de David.

## Arreglo pequeño (punto 3)

No hecho: el único rojo activo de main (main-contratos, 7 contratos en 5 ficheros, cambio de esquema de ediciones) no es pequeño y lo lleva la fila contratos-en-main; Recommendations QA es de rediseño/visual.

## Verificación

`python scripts/pendientes_indice.py --comprobar`: válidas. Índice regenerado (no versionado).
