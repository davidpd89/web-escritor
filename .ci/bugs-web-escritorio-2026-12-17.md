# Fuente `escritorio` en bugs-web nocturno (17/12/2026)

Tarea del jefe (16/12), tras fusionar #2365 y #2381 (comprobado: ambas MERGED).

## Cambios
- `.github/workflows/bugs-web-nocturno.yml`: sin jobs nuevos. Pasos añadidos al job `detectar`: setup-node 22, `npm ci --ignore-scripts` + Chromium de Playwright (`scripts/ci/playwright-install-deps.sh full chromium`), `node qa/recorrido-clics-escritorio.mjs publicada escritorio.json` (un hallazgo no es fallo), `--fuente escritorio=qa-artifacts/escritorio.json` y el JSON en el artefacto. Workflow no obligatorio, programado: no toca el presupuesto de la puerta (ADR 0008/0009).
- `scripts/bugs_web.py`: adaptador `_hallazgos_escritorio` ({hallazgos:[{tipo,detalle,ruta}]} -> clase/detalle/donde), registrado en `LECTORES` y `COMANDOS`.
- `tests/test_bugs_web.py`: clase `Escritorio` (un hallazgo; salida vacía).

## Verificado
- pytest: test_bugs_web, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas: 60 passed.
- `scripts/puerta_previa.py`: ver resultado en el resumen de la PR.

## Pendiente
- Primera ejecución real del workflow (workflow_dispatch tras fusionar): no probada; la instalación de Playwright en ese job es lo único no ejecutado todavía.

## Cierre (17/12, tarde)
- Merge con origin/main hecho (fast-forward; un `git merge` colgado por contención de git se mató y se rehízo limpio).
- Comprobado en local: test_bugs_web 15 passed; test_reparar_en_origen 30, test_check_reading_data_cobertura 5, test_gh_listas 10 passed.
- NO completados por tiempo (equipo saturado, timeout 400-500 s): tests/test_git_rutas_nul.py y scripts/puerta_previa.py. Los comprueba la CI.
- Pendiente: `workflow_dispatch` de prueba de bugs-web-nocturno (lo lanza el jefe tras fusionar).
