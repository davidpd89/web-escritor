# Puerta: jobs cortos fusionados y un nivel menos de cola (17/12/2026)

Tarea del jefe (17/12). Causa medida en #2418 (`.ci/actions-causas-2026-12-17.md`): la espera de runner en los niveles
en serie de la puerta es la nº 1 del tiempo de fusión (13.217 min en 7 días, **1.888 min/día**); cada push lanza ~35
jobs, 14 de menos de 90 s, y `Required merge gate` cierra el camino crítico en el 81 % de las PR.

## 1. Medida: jobs de `required-merge-gate.yml`

`python scripts/puerta_jobs.py --runs 150` (mismo método que `scripts/ci_tiempos.py` de #2418, que aún no está en main:
espera = creado → arranque del job, duración = arranque → fin; nivel por `needs`). 150 runs de PR en verde del
14/12 19:06 al 17/12 09:32 UTC. Datos: [`puerta-jobs-2026-12-17.json`](puerta-jobs-2026-12-17.json).

| Nivel | Job | Duración p50 / p90 (s) | Espera de runner p50 / p90 (min) | < 90 s |
|---|---|---|---|---|
| 1 | Comprobaciones previas (`previa`) | 6 / 11 | 18,2 / 47,6 | sí |
| 1 | Orden de los contratos (`orden`) | 25 / 36 | 16,8 / 52,5 | sí |
| 2 | Construir generados (`construir`, needs previa) | 49 / 949 | 22,6 / 56,4 | sí |
| 2 | SonarCloud sin suspender (`sonar`, needs previa) | 6 / 218 | 24,0 / 56,6 | sí |
| 3 | Contratos Python 1/3 · 2/3 · 3/3 | 853 · 858 · 790 | 40,7 · 45,3 · 40,0 (p50) | |
| 3 | Comprobaciones del artefacto | 586 / 763 | 42,2 / 88,0 | |
| 3 | Evidencia de publicación 2/3 · 3/3 | 325 · 415 | 41,5 · 47,4 (p50) | |
| 3 | public-artifact-contract | 320 / 403 | 40,1 / 87,5 | |
| 3 | Humo del catálogo (79 corridos, 71 saltados) | 275 / 311 | 38,2 / 85,9 | |
| 4 | Required merge gate | 3 / 5 | 13,4 / 37,8 | sí |
| 5 | Avisar al controlador de fusión (6 corridos) | 4 / 5 | 11,4 / 14,0 | sí |

Las esperas de estos 3 días (cola cargada, main rojo el 17/12) son mayores que las de la semana de #2418, donde el
paso a `Construir generados` esperaba p50 3,5 / p90 36,5 min y aparecía en 231 cadenas críticas (2.634 min, 376 min/día).

## 2. Propuesta (aplicada en esta PR)

| Job corto | ¿Paralelismo real? | Decisión |
|---|---|---|
| `previa` (6 s, nivel 1) | No: todo lo espera | Dentro de `construir`, delante; falla igual de pronto (borrador, lock, arquitectura) |
| `orden` (25 s, nivel 1) | Casi nada: acaba mucho antes que `construir` | Dentro de `construir`, tras la previa; sube la misma lista por artefacto |
| `construir` (49 s, nivel 2) | — | Pasa a nivel 1: único job del nivel; `# corto:` justificado (no hay job anterior) |
| `sonar` (6 s, nivel 2) | No en el camino crítico | Paso final de `Evidencia de publicación (3/3)` (415 s; con Sonar p90 633 s < contratos p50 790-858 s; peor caso 1.015 s < contratos p90 1.139 s) |
| `Required merge gate` (3 s) | — | Se queda: es el check obligatorio; fusionarlo cambiaría su nombre. `# corto:` |
| `Avisar al controlador` (4 s) | — | Se queda: único job con `actions: write` (ADR 0009, nota 17/12). `# corto:` |

Números:

- **Jobs por push de la puerta: 14 → 11** (−21 %); en toda la PR, 22 → 19 declarados (~35 → ~32 jobs por push).
  Con ~20.900 jobs/semana en #2418, unos 1.800 jobs menos a la semana en la cola. En borrador: 2 jobs → 1.
- **Niveles: 5 → 4; cadena crítica: previa → construir → contratos → gate (4) pasa a construir → contratos → gate (3).**
  Una espera de runner menos por push en el camino crítico: −3,5 min p50 / −36,5 min p90 con los datos de la semana
  (≈ −376 min/día de los 1.888), −22,6 min p50 con los de estos 3 días.
- **Ejecución en serie**: +31 s como máximo (previa 6 + orden 25 delante de la construcción), menos un checkout y un
  `pip install` que ya no se repiten. Neto: el tiempo total baja (la espera ahorrada es ≥ 7 veces lo añadido en p50).
- **Checks obligatorios: sin cambios** (`Required merge gate`, `public-artifact-contract`; ningún otro nombre del
  ruleset sale de este workflow).

## 3. Contrato

- `config/checks-requeridos.json` → `pr.presupuesto_jobs` 22 → 19 y `pr.puerta`: `tope_jobs` 11, `tope_niveles` 4,
  `corto_s` 90 y `p50_s` de cada job (medido; `construir` y `evidencia-3` estimados como suma hasta tener medida).
- `tests/test_ci_arquitectura.py`: `test_la_puerta_no_pasa_del_tope_de_jobs_ni_de_niveles`,
  `test_ningun_job_corto_de_la_puerta_sin_justificar` (cada job con su p50 y, si < 90 s, comentario `# corto: <motivo>`
  pegado encima o dentro del job) y `ContratoJobsCortos` (el comentario del job vecino no cuenta; comprobado con un
  mutante: sin la marca de `required-merge-gate` el test falla).
- Tests adaptados a la estructura nueva: `test_gate_espera.py` (+ Sonar en la evidencia 3/3), `test_ci_borradores.py`,
  `test_toca_catalogo.py`; `scripts/gate-local.py` (`needs.construir.outputs`). `tests/test_puerta_jobs.py` (sin red).
- ADR 0009: nota del 17/12 (2).

## 4. Verificado y pendiente

- **Comprobado en local**: `test_ci_arquitectura`, lo tocado y los tres de ANTES DE CADA PUSH: 121 tests y 155 subtests
  en verde. `puerta_previa.py`: 142 de 146. Fallan 4 ajenos al cambio: `test_builders_versiones_vigentes` y
  `test_git_rutas_nul` leen generados locales desfasados (los comprueba la CI), y `test_confirmar_fallos` y
  `test_night_autorepair` fallan por un `UnicodeDecodeError` al leer `tasklist` en Windows. PR: #2436.
  **No comprobado**: la CI remota con la estructura nueva; el
  primer run real dirá la duración de `construir` fusionado (estimada 80 s) y si Sonar llega a tiempo en la evidencia.
- **Pendiente**: tras unos días en main, `python scripts/puerta_jobs.py --runs 150` y actualizar `p50_s` con lo medido;
  la espera ahorrada se ve en la métrica de #2418 (`scripts/ci_tiempos.py`) cuando esté en main.
- Fila de pendientes ACTIONS: «espera de runner por niveles en serie» → esta PR.
- **Procesos**: ninguno temporal en marcha. Sin navegador ni consultas a GPT (no hacía falta redactar ni investigar fuera).
