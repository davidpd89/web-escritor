# Post-deploy deep audit: static-regression partido en 4 trozos (24/12/2026)

Fila: `.ci/pendientes/actions/2026-12-24-post-deploy-deep-audit-sin-ningun-run-co.md` (PR previa #2859).

## Medido (run 51534340351, sha c704004e7, job static-regression, cancelado a los 60 min)

| Paso | min |
|---|---|
| Setup + materializar (caché de generados, ya reutilizada) | ~1,2 |
| Pasos ligeros (reloj, discovery, `node --check`) | ~0,6 |
| Contracts not covered by the PR gate (orphan 3,7 + responsive 6,4) | 10,2 |
| Re-run global static contracts (23 contratos en serie) | 36,4 |
| Generate consolidated static evidence (release-readiness entero, 42 checks en 4 CPU) | >12,4 (cortado) |

Contratos más lentos del «Re-run» (en serie): local-assets 3,9; internal-graph 4,3; social-cards 2,8; dom-integrity 3,2;
heading 3,2; jsonld 2,7; html-safety 3,2; a11y 3,3; document-form 3,3; global-discoverability 1,5; copy-tildes 1,7.

Clave: 17 de los 23 contratos del «Re-run» están en `CHECKS` de `scripts/release-readiness.py` con el mismo comando,
y en postdeploy readiness corre sin `--omitir-cubiertos`: se ejecutaban dos veces en el mismo job y commit (~30 min).
Solo 6 eran exclusivos: breadcrumb-parity, asset-versions, secrets, email-exposure, text-encoding, html-safety.

## Cambio (PR única)

- `static-regression` → matriz `trozo: [1,2,3,4]`, `fail-fast: false`, grupo de concurrencia por trozo (con uno común
  y `queue: max` irían en fila). `timeout-minutes` sigue en 60.
- Cada trozo: materializa desde la caché (como antes) y corre `release-readiness.py --parte K/4` (reparto LPT ya
  existente) + su parte de los contratos exclusivos: T1 responsive + pasos ligeros; T2 orphan; T3 html-safety +
  text-encoding; T4 breadcrumb, asset-versions, secrets, email-exposure.
- Los 17 repetidos salen del «Re-run» porque release-readiness ya los ejecuta en el mismo run: no se quita ninguna
  comprobación. Un artefacto por trozo: `postdeploy-static-evidence-K` (nadie descargaba el antiguo).
- `tests/test_postdeploy_trozos.py`: ≤4 trozos, grupo por trozo, readiness `--parte matrix/4` cubre `CHECKS`
  entero sin repetir, y la unión de trozos ∪ readiness contiene la lista completa congelada de 25 contratos.

Estimación por trozo: ~2 min setup + ≤6,5 min contratos + parte de readiness (~1/4) → objetivo <30 min. No medido aún.

## Verificado / pendiente

Comprobado en local (worktree parcial, Windows):
- `tests/test_postdeploy_trozos.py` (nuevo), `test_postdeploy_sin_duplicados`, `test_release_readiness_cubiertos`,
  `test_postdeploy_ventana`, `test_auditoria_ambito`, `test_site_clock_window`, `test_workflows_dist_con_pagefind`,
  `test_esperar_cache_main`, `test_main_qa_seleccion`, `test_qa_tras_fusion`, `test-ci-pr-concurrency`,
  `test-workflow-run-solo-main`, `test_gh_listas`, `test_git_rutas_nul`: verdes (un fallo inicial era mío, un
  comentario que nombraba `--omitir-cubiertos`; corregido).
- «Contratos en main» rojo a las 10:35 (`test_reading_texts_aligerar`): sigue rojo en 7cb5f84, arreglado en main por
  #2894; el commit va sobre efc0edf.

No comprobado en local: `test_reparar_en_origen` y `test_check_reading_data_cobertura` (necesitan `data/` entero; el
checkout de `data/` se pasó dos veces de 10 min en este equipo) y `puerta_previa.py`: los cubre Actions.

Pendiente: fusión por auto-merge, dispatch de `postdeploy-deep-audit.yml` en main y verde de los 4 trozos (<30 min
cada uno). La fila se cierra ([x]) solo con ese run verde.
