# jefe15: puerta de PR rápida (ADR 0009) — 16/12/2026

## Qué se hizo
- **Fase A** (solo runs existentes, 0 runs nuevos): `scripts/ci_valor_checks.py` mide por check duración y cola (p50/p90),
  minutos, rojos clasificados (real / flake / cancelado / sin jobs / sin resolver), valor marginal frente a la puerta
  rápida y rojos de main. Datos en `.ci/valor-checks-2026-12-16.json` (60 días, 23.639 runs). Consulta a GPT High con
  búsqueda web (Edge 9263, solo mi pestaña): `.ci/jefe15-gpt-ci-2026-12-16.txt`.
- **Fase B**: ADR 0009 (`docs/decisiones/0009-puerta-de-pr-rapida-y-qa-pesada-tras-fusionar.md`) y su configuración:
  - `config/checks-requeridos.json`: única fuente de lo obligatorio, de lo que corre tras fusionar, de la transición y del SLO.
  - `config/ruleset-esperado.json`: 7 obligatorios (antes 10).
  - `scripts/ci_plan.py`: lee de la base `pr.suites_ci_plan`; Pa11y, Lighthouse y reflow dan `run=false` en la PR.
  - Lighthouse: `push` a main y noche; los tres con grupo de concurrencia `main`/`noche` (un activo, un pendiente).
  - Puerta: paso de `previa` que ejecuta el `tests/test_ci_arquitectura.py` de `origin/main` contra los ficheros de la PR.
  - `tests/test_ci_arquitectura.py`, `tests/test_ci_valor_checks.py`, `tests/test_pr_solo_obligatorios.py` (ahora lee la config).
  - Pulso: comprobación `slo_ci` (SLO p50 ≤ 30 / p90 ≤ 60 min de PR pequeña; aviso a los 2 días seguidos y si un check
    posterior a la fusión pasa 30 días sin cazar nada).
  - `scripts/ruleset_aplicar.py`: aplica el ruleset esperado (diferencia por defecto; `--aplicar --guardar`).
  - Lección `ci-pesada-en-la-pr-sin-valor-medido`; `.ci/PENDIENTES.md` («Jefe 16/12»); `.ci/jefe-2026-12-16.md`.

## Tabla de valor por check (60 días) y decisión
| Check | Runs | Dur. p50/p90 | Cola p90 | Min job (est.) | Rojos reales | No visto por la puerta | Flake | Cancel. | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| Puerta (11 jobs) | 3.984 | 24/79 | 24 | 64.100 | 485 | 484 | 14 | 1.300 | se queda |
| content-indexes ×3 | 3.650 | 14/48 | 26 | 24.000 | 215 | 76 | 2 | 641 | se queda; optimizar con caché/artefacto (F4) |
| Regresión visual | 3.652 | 4/32 | 20 | 2.300 | 56 | 37 | 14 | 339 | se queda |
| pr-marcadores | 1.402 | 1/11 | 10 | 140 | 3 | 2 | 0 | 161 | se queda |
| Pa11y ×4 | 3.650 | 14/58 | 37 | 22.000 | 36 | 21 | 3 | 628 | sale: main + noche |
| Lighthouse | 3.652 | 8/36 | 24 | 4.500 | 6 | 2 | 2 | 418 | sale: main + noche |
| Reflow ×8 | 3.649 | 33/108 | 38 | 91.600 | 95 | 56 | 2 | 871 | sale: main + noche (riesgo vigilado) |

Jobs de la puerta con 0 rojos en 45 días: `Evidencia de publicación (2/3)` (candidata a «Contratos en main» en el siguiente ciclo).
Rojos de main (281 en 60 días): casi todos de QA que ya corre solo tras fusionar; los que un check de PR habría evitado son
«Contratos en main tras fusionar» (9; los evita el controlador con strict) y Sitewide Reflow QA (14).

## Antes y después
| | Antes (medido, 60 d) | Después |
|---|---|---|
| Jobs declarados por PR | 30 | 21 (presupuesto fijado por contrato) |
| Minutos de job por run de PR (est.) | ~56 | ~23 (−58 %): salen 118.100 de 208.700 min |
| Puerta, p50/p90 de duración | 24 / 79 min | **pendiente de medir** (la cola baja al salir ~57 % de la carga) |
| PR pequeña, creación a fusión | p50 76,8 min, p90 625,5 min (600 PR) | **pendiente**: lo medirá el pulso (`slo_ci`), SLO 30/60 |

No hay «después» medido: no se lanzó ningún run de verificación, como ordenó David.

## Comprobado
- Tests locales en verde (162): `test_ci_arquitectura`, `test_workflow_policy`, `test_merge_controller`,
  `test_pr_solo_obligatorios`, `test_ci_valor_checks`, `test_ci_plan`, `test_ci_borradores`, `test_lecciones`, `test_pulso`,
  `test_gh_listas`, `test_reparar_en_origen`, `test_check_reading_data_cobertura`.
- `scripts/ruleset_aplicar.py` (sin `--aplicar`) contra GitHub: quita `lighthouse`, `pa11y-baseline`, `reflow-sitewide`; no añade nada.
- El script y la caché de Fase A corren de extremo a extremo con `--dias 60` y `--dias 2`.

## Pendiente (no comprobado)
- CI de la PR y fusión (lanzada con `gh pr ready` y auto-merge; sin veredicto en este informe). No se ha ejecutado el paso
  nuevo de la puerta contra GitHub: en esta PR `origin/main` aún no tiene el test y se omite.
- **Ruleset**: tras fusionar, `python scripts/ruleset_aplicar.py --aplicar --guardar .ci/ruleset-aplicado-<fecha>.json`
  y dejar ese JSON en `.ci/`. Sin hacer: el ruleset no se toca antes de fusionar.
- Después: vaciar `transicion` de `config/checks-requeridos.json` y quitar `pull_request` de los tres workflows (el contrato lo exige).
- Strict y controlador real (#2350, 21 PR abiertas): no hechos; strict solo con el controlador real y los auto-merge vaciados.
- Revert automático por el controlador: sin diseñar (criterios en el ADR).
- Reflow smoke en la PR (recomendación de GPT, P0 según su crítica): decisión pendiente de datos de main.
- Los workflows de QA pesada en `push` a main no se han ejecutado todavía bajo la nueva configuración (Lighthouse en `push`
  y `schedule` es nuevo): su primer rojo aparecerá en el pulso/autorreparación.
- Procesos: cerrada la consulta de GPT (9263 es del usuario; solo se usó una pestaña); no queda nada temporal propio activo.

## Prompt para seguir
«Lee `.ci/jefe15-ci-puerta-rapida-2026-12-16.md`. Si la PR del ADR 0009 está fusionada, aplica el ruleset con
`scripts/ruleset_aplicar.py --aplicar --guardar .ci/ruleset-aplicado-<fecha>.json`, deja el JSON y la config en una PR
pequeña que vacíe `transicion` y quite `pull_request` de pa11y, lighthouse y reflow.»
