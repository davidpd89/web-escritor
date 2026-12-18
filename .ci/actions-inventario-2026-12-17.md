# Inventario de workflows (17/12/2026)

Generado con `python scripts/ci_tiempos.py --desde-datos <datos> --md-inventario -` (datos: 10-17/12/2026). Resumen y
lectura en [actions-causas-2026-12-17.md](actions-causas-2026-12-17.md), sección 3.

- Disparadores: `push[main; paths]` = push a main con filtro de rutas; `manual` = `workflow_dispatch`; `llamado` = reutilizable.
- Dur. med.: mediana (min) de los runs en verde de la semana. Espera med.: mediana (min) entre crear el job y arrancar,
  de los jobs muestreados (los del último push de cada PR y los 3 últimos runs de cada workflow que no es de PR);
  `n/m` = sin muestra.
- Oblig.: algún job suyo es un check obligatorio del ruleset de main (10 contextos el 17/12).
- Jobs < 90 s: nombres de job distintos con mediana de duración inferior a 90 s (solo ocupan cola).
- Rojo en main: runs seguidos en rojo (push o cron en main) y fecha del primero de la racha.
- Marcas: `duplicado_pr_y_main` = corre completo en PR y en push a main; `rojo_en_main` = 2 o más runs rojos seguidos;
  `pr_no_obligatorio_*` = escucha `pull_request` sin ser obligatorio (ninguno hoy).

| Workflow | Disparadores | Jobs (YAML) | Oblig. | Runs PR / main | Dur. med. min | Espera med. min | Jobs < 90 s | Rojo en main | Marcas |
|---|---|---|---|---|---|---|---|---|---|
| a11y-regressions-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 15 | 66.9 | 110.0 |  | 5 runs desde 2026-12-14 | rojo_en_main |
| analisis-estatico.yml | manual, schedule[1 cron] | 2 | no | 0 / 1 | 40.7 | 35.2 | 2 |  |  |
| analytics-hostname-allowlist-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 3.8 | 13.8 | 1 |  |  |
| assistant-copy-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 5.9 | 10.2 | 1 |  |  |
| assistant-hardening-qa.yml | push[main; paths], manual | 2 | no | 0 / 22 | 82.2 | 41.4 | 1 | 11 runs desde 2026-12-13 | rojo_en_main |
| atlas-catalogue-qa.yml | manual, push[main; paths] | 1 | no | 0 / 43 | 15.2 | 56.9 |  |  |  |
| atlas-contract.yml | push[main; paths], manual | 1 | no | 0 / 2 | 5.8 | 5.3 | 1 |  |  |
| atlas-directory-sync.yml | schedule[1 cron], manual | 1 | no | 0 / 1 | n/m | 2.5 | 1 | 1 runs desde 2026-12-14 |  |
| autor-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 28.8 | 58.2 |  |  |  |
| broken-links.yml | push[main; paths], schedule[1 cron], manual | 1 | no | 0 / 50 | 26.1 | 5.0 |  |  |  |
| bypass-usado.yml | push[main] | 1 | no | 0 / 285 | 2.1 | 21.2 | 1 |  |  |
| calidad-html-css.yml | manual, schedule[1 cron] | 1 | no | 0 / 1 | 29.8 | 29.3 | 1 |  |  |
| carcasa-publica-qa.yml | push[main; paths], manual | 1 | no | 5 / 60 | 19.4 | 80.2 |  |  |  |
| catalogo-duplicados.yml | manual, schedule[1 cron] | 1 | no | 0 / 1 | 10.7 | 10.3 | 1 |  |  |
| ci-plan.yml | llamado | 1 | no | 0 / 0 | n/m | n/m |  |  |  |
| codeql.yml | push[main; paths], schedule[1 cron], manual | 1 | no | 53 / 195 | 7.3 | 5.3 | 1 |  |  |
| content-index-check.yml | pull_request, manual | 4 | sí | 785 / 0 | 35.8 | 1.7 | 3 |  |  |
| content-parity-manecillas.yml | push[main; paths], manual | 1 | no | 0 / 17 | 35.2 | 137.8 |  |  |  |
| convocatorias-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 22.1 | 1.6 |  |  |  |
| cross-engine-smoke.yml | push[main; paths], manual | 1 | no | 5 / 51 | 25.7 | 82.1 |  |  |  |
| cuaderno-browser-qa.yml | push[main; paths], manual | 1 | no | 7 / 18 | 47.7 | 127.3 |  |  |  |
| cuaderno-topics-browser-qa.yml | push[main; paths], manual | 1 | no | 7 / 15 | 47.5 | 11.2 |  |  |  |
| deploy-pages.yml | push[main], schedule[2 cron], manual | 4 | no | 0 / 165 | 52.7 | 2.7 | 1 |  |  |
| design-evidence-hardening.yml | push[main; paths], manual | 1 | no | 0 / 14 | 45.3 | 173.3 |  |  |  |
| duplicados-codigo.yml | manual, schedule[1 cron] | 1 | no | 0 / 1 | 1.9 | 1.5 | 1 |  |  |
| editorial-facts-check.yml | push[main; paths], manual | 1 | no | 0 / 15 | 36.8 | 69.1 |  |  |  |
| editoriales-browser-qa.yml | push[main; paths], manual | 1 | no | 3 / 16 | 44.9 | 112.2 |  |  |  |
| empleados-expertos.yml | schedule[2 cron], manual | 1 | no | 0 / 8 | 2.6 | 19.0 | 1 |  |  |
| empleados-latido.yml | manual, schedule[1 cron] | 1 | no | 0 / 7 | 8.1 | 31.2 | 1 |  |  |
| eventos-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 12 | 101.5 | 153.9 |  |  |  |
| explore-territories-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 46.7 | 60.8 |  | 2 runs desde 2026-12-16 | rojo_en_main |
| ferias-archive-parity-qa.yml | push[main; paths], manual | 2 | no | 0 / 12 | 78.8 | 55.0 | 1 |  |  |
| ferias-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 60.6 | 46.0 |  |  |  |
| findability-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 22 | 65.5 | 197.2 |  |  |  |
| generados-main.yml | push[main], manual | 1 | no | 0 / 285 | 12.6 | 19.6 | 1 |  |  |
| global-discoverability-closure-qa.yml | push[main; paths], manual | 2 | no | 0 / 20 | 78.2 | 50.8 |  |  |  |
| gsc-sitemaps.yml | manual, schedule[1 cron] | 1 | no | 0 / 1 | 5.9 | 4.8 | 1 |  |  |
| higiene-repo.yml | push[main; paths], manual, schedule[1 cron] | 5 | no | 22 / 10 | 12.7 | 11.3 | 4 |  |  |
| home-editorial-fallback-qa.yml | push[main; paths], manual | 1 | no | 0 / 12 | 6.5 | 12.1 |  |  |  |
| home-map-interaction-qa.yml | push[main; paths], manual | 1 | no | 2 / 14 | 38.9 | 180.8 |  |  |  |
| identity-public-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 106.2 | 155.7 |  |  |  |
| image-format-ladder-qa.yml | push[main; paths], manual | 1 | no | 0 / 16 | 46.1 | 58.4 |  |  |  |
| indexnow-after-deploy.yml | workflow_run[main] | 1 | no | 0 / 0 | 1.8 | 5.5 | 1 |  |  |
| lab-mejoras-offline.yml | manual | 1 | no | 0 / 0 | n/m | n/m |  |  |  |
| lighthouse-ci.yml | pull_request, manual | 2 | sí | 785 / 0 | 14.8 | 0.1 | 2 |  |  |
| limpiar-ramas-automation.yml | schedule[1 cron], manual | 1 | no | 0 / 1 | 1.1 | 0.0 | 1 |  |  |
| live-compression-origin-audit.yml | push[main; paths], manual | 1 | no | 0 / 2 | 7.9 | 7.5 | 1 |  |  |
| live-production-pwa-qa.yml | workflow_run[main], schedule[1 cron], manual | 1 | no | 0 / 6 | 2.3 | 16.5 | 1 |  |  |
| live-security-headers-audit.yml | push[main; paths], manual | 1 | no | 0 / 2 | 10.6 | 10.2 | 1 |  |  |
| machine-authority-check.yml | push[main; paths], manual | 1 | no | 0 / 2 | 12.2 | 1.0 |  |  |  |
| main-contratos.yml | push[main; paths], manual | 1 | no | 0 / 102 | 29.2 | 23.3 |  |  |  |
| main-qa.yml | push[main], manual | 1 | no | 0 / 269 | 2.4 | 27.9 | 1 |  |  |
| manecillas-buy-cta-qa.yml | push[main; paths], manual | 1 | no | 0 / 15 | 4.3 | 20.1 | 1 |  |  |
| manecillas-fragments-nav-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 41.0 | 124.1 |  |  |  |
| manecillas-funnel-qa.yml | push[main; paths], manual | 1 | no | 0 / 15 | 4.5 | 19.3 | 1 |  |  |
| mejoras-web-grupo.yml | manual | 1 | no | 0 / 0 | n/m | n/m |  |  |  |
| mejoras-web-preview.yml | manual | 1 | no | 0 / 0 | n/m | n/m |  |  |  |
| merge-controller.yml | schedule[1 cron], push[main], manual | 1 | no | 0 / 8 | 11.3 | 17.6 | 1 |  |  |
| metodo-semanal.yml | schedule[1 cron], manual | 1 | no | 0 / 0 | n/m | n/m |  |  |  |
| metodologia-editorial-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 26.5 | 25.8 |  |  |  |
| navigation-menus-qa.yml | push[main; paths], manual | 1 | no | 2 / 21 | 58.9 | 117.0 |  | 3 runs desde 2026-12-16 | rojo_en_main |
| navigation-roundtrip-audit.yml | push[main; paths], schedule[1 cron], manual | 1 | no | 14 / 24 | 20.8 | 50.8 |  |  |  |
| newsletter-consent-qa.yml | push[main; paths], manual | 1 | no | 2 / 20 | 31.4 | 142.4 |  |  |  |
| npm-supply-chain-watch.yml | schedule[1 cron], manual | 1 | no | 0 / 8 | 4.0 | 22.8 | 1 |  |  |
| ortografia.yml | push[main; paths], manual, schedule[1 cron] | 1 | no | 31 / 58 | 2.1 | 5.1 | 1 |  |  |
| pa11y-baseline.yml | pull_request, push[main; paths], manual | 3 | sí | 785 / 119 | 25.4 | 2.4 | 3 |  | duplicado_pr_y_main |
| performance-budget-qa.yml | push[main; paths], manual | 1 | no | 0 / 51 | 20.6 | 49.5 | 1 |  |  |
| postdeploy-deep-audit.yml | push[main; paths], workflow_run[main], schedule[1 cron], manual | 7 | no | 27 / 55 | 28.4 | 0.0 | 5 | 14 runs desde 2026-12-15 | rojo_en_main |
| pr-marcadores.yml | pull_request[main], manual | 1 | sí | 886 / 0 | 2.5 | 2.5 | 1 |  |  |
| premios-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 46.0 | 86.8 |  |  |  |
| prensa-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 79.8 | 73.6 |  |  |  |
| privacy-legal-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 40.0 | 32.7 |  |  |  |
| pro-resources-qa.yml | push[main; paths], manual | 2 | no | 21 / 19 | 52.3 | 3.0 |  |  |  |
| production-smoke-monitor.yml | push[main; paths], manual, schedule[1 cron] | 1 | no | 0 / 12 | 3.9 | 18.8 | 1 |  |  |
| public-time-semantics-qa.yml | push[main; paths], schedule[1 cron], manual | 1 | no | 29 / 69 | 2.2 | 8.2 | 1 |  |  |
| pwa-offline-qa.yml | push[main; paths], manual | 1 | no | 0 / 2 | 2.3 | 1.0 | 1 |  |  |
| qa-gpt-grupo.yml | manual | 1 | no | 0 / 0 | n/m | n/m |  |  |  |
| radar-clock-refresh.yml | schedule[4 cron], push[main; paths], manual | 1 | no | 0 / 31 | 4.7 | 13.6 |  | 7 runs desde 2026-12-16 | rojo_en_main |
| radar-source-monitor.yml | schedule[1 cron], manual | 1 | no | 0 / 3 | 10.3 | 6.7 |  |  |  |
| reading-catalogue-reaper.yml | workflow_run[main], schedule[1 cron], manual | 2 | no | 0 / 12 | 3.0 | 1.6 | 2 |  |  |
| reading-catalogue-sync.yml | schedule[3 cron], manual | 3 | no | 0 / 22 | 100.3 | 20.9 | 2 |  |  |
| reading-coverage-check.yml | schedule[1 cron], manual | 1 | no | 0 / 7 | 20.2 | 18.1 |  |  |  |
| reading-failure-resilience.yml | push[main; paths], schedule[1 cron], manual | 1 | no | 26 / 52 | 13.5 | 2.3 |  | 37 runs desde 2026-12-12 | rojo_en_main |
| reading-general-catalogue-ux-qa.yml | push[main; paths], manual | 1 | no | 25 / 88 | 1.8 | 4.7 | 1 |  |  |
| reading-growth-simulation.yml | schedule[1 cron], manual | 1 | no | 0 / 7 | 18.7 | 11.2 |  | 6 runs desde 2026-12-11 | rojo_en_main |
| reading-intake-qa.yml | schedule[1 cron], manual | 2 | no | 0 / 1 | n/m | 9.4 | 4 | 1 runs desde 2026-12-14 |  |
| reading-pinterest-rss-qa.yml | push[main; paths], manual | 1 | no | 0 / 2 | 4.1 | 20.3 | 1 |  |  |
| reading-telegram-preview.yml | manual, push[main; paths] | 1 | no | 0 / 3 | 4.2 | 3.8 | 1 |  |  |
| reading-telegram-publish.yml | schedule[8 cron], manual | 1 | no | 0 / 52 | 4.0 | 37.4 | 1 |  |  |
| recommendations-browser-qa.yml | push[main; paths], manual | 1 | no | 20 / 90 | 25.2 | 5.0 |  | 16 runs desde 2026-12-14 | rojo_en_main |
| regenerar-pr.yml | manual | 1 | no | 0 / 0 | 36.4 | 9.8 |  |  |  |
| required-merge-gate.yml | pull_request[main], manual | 14 | sí | 783 / 0 | 49.5 | 5.5 | 5 |  |  |
| research-editoriales-offline.yml | push[main; paths], manual | 1 | no | 10 / 87 | 2.2 | 9.4 | 1 |  |  |
| revision-existente.yml | schedule[1 cron], manual | 1 | no | 0 / 7 | 5.0 | 10.9 | 1 |  |  |
| samuel-ecosystem-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 16 | 41.7 | 94.4 |  |  |  |
| section-context-parity-qa.yml | push[main; paths], manual | 2 | no | 0 / 0 | n/m | n/m |  |  |  |
| sitewide-console-errors-qa.yml | push[main; paths], manual | 1 | no | 5 / 51 | 27.3 | 14.2 |  |  |  |
| sitewide-reflow-qa.yml | pull_request, push[main; paths], manual, schedule[1 cron] | 4 | sí | 785 / 142 | 41.5 | 2.6 | 4 |  | duplicado_pr_y_main |
| small-ui-audit.yml | push[main; paths], schedule[1 cron], manual | 1 | no | 30 / 63 | 14.1 | 4.8 | 1 |  |  |
| staging-smoke-test.yml | manual, schedule[1 cron] | 1 | no | 0 / 7 | 5.3 | 14.4 | 1 |  |  |
| third-party-integrations-qa.yml | push[main; paths], manual | 1 | no | 0 / 15 | 48.2 | 61.5 |  |  |  |
| tools-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 14 | 88.8 | 175.3 |  |  |  |
| tools-events-memory-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 68.3 | 93.3 |  |  |  |
| tools-publishing-browser-qa.yml | push[main; paths], manual | 1 | no | 0 / 13 | 31.2 | 34.1 |  |  |  |
| tools-structure-browser-qa.yml | manual, push[main; paths] | 1 | no | 0 / 12 | 54.1 | 150.3 |  |  |  |
| visual-regression-qa.yml | pull_request, manual | 3 | sí | 785 / 0 | 7.3 | 0.0 | 3 |  |  |
| weekly-full-audit.yml | schedule[2 cron], manual | 2 | no | 0 / 14 | 1.8 | 12.0 | 2 | 1 runs desde 2026-12-16 |  |
