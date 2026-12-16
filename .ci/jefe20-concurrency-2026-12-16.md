# jefe20 — concurrency en workflows (2026-12-16)

## Hallazgo
- Solo 7 workflows tienen trigger `pull_request` real (el resto son push a main/cron). Los 7 ya declaraban `concurrency` con grupo `workflow + nº de PR` y `cancel-in-progress` (expresión que es true en `pull_request`). Los runs obsoletos de PR ya se cancelan; la cola (~86 queued) son runs vigentes de ~20 PR distintas, no obsoletos.
- Hueco real: 11 workflows de QA con push a main no coalescían (`cancel-in-progress` solo en PR, grupo por run_id en push).

## Cambios
Patrón ADR 0003 (grupo por `github.ref` en push + cancel en push) en: atlas-contract, cuaderno-browser-qa, cuaderno-topics-browser-qa, live-compression-origin-audit, live-security-headers-audit, pro-resources-qa, public-time-semantics-qa, reading-general-catalogue-ux-qa, reading-pinterest-rss-qa, reading-telegram-preview, small-ui-audit.
Test nuevo: tests/test_ci_concurrencia.py (todo pull_request declara concurrency, cancel y grupo por PR). No se llamó test_ci_arquitectura.py: #2366 lo crea.

## No tocado
- lighthouse-ci, pa11y-baseline, required-merge-gate, sitewide-reflow-qa (#2366, jefe15). Pa11y y reflow siguen sin coalescer en push a main: hacerlo tras fusionar #2366.
- deploy-pages, main-qa, postdeploy-deep-audit, production-smoke-monitor, codeql, higiene-repo, ortografia (deliberado).

## Cola (gh run list, 16/12)
- Antes: 89 queued / 10 in_progress. Ahora (sin efecto aún; PR sin fusionar): 86 / 9.
- Después: pendiente de medir tras la fusión.

## Verificación
pytest (test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_ci_concurrencia): 42 passed. "Contratos en main tras fusionar" en success.
