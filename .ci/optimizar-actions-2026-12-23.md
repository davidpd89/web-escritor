# Optimizar GitHub Actions (23/12/2026)

Rama `ci/optimizar-actions`. Tarea: menos minutos de runner y menos cola, con la misma protección.

## Medida (gh api, últimas 24 h, 1.000 runs; minutos de **job**, no de pared)

Total: **14.977 min de runner**. La «pared» que se usó en el encargo (run_started_at→updated_at) incluye la cola y
exagera los workflows pequeños: Marcadores de salto de CI son 35 min de runner al día (97 jobs) y Bypass usado, 5 (38 jobs).

| Workflow | min de job/día | Nota |
|---|---:|---|
| Required merge gate | 6.469 | 1.754 en runs cancelados por un push nuevo; Contratos Python 3×~13 min |
| Check content indexes | 2.717 | **1.012 min de espera ociosa** a «Construir generados» (186 jobs, media 5,4, p90 15,7) |
| Sitewide Reflow QA | 1.002 | 10 de 16 runs en rojo |
| Contratos en main tras fusionar | 807 | red de después (ADR 0010): se mantiene |
| Deploy Pages | 793 | job `indexnow`: **13-23 min por despliegue** reconstruyendo la web anterior (~300 min/día) |
| Pa11y / Generados en main / Recommendations / CodeQL | 425 / 340 / 250 / 179 | |

Las QA de main ya coalescen (un activo y un pendiente, ADR 0009): poner cancel-in-progress haría que en una ráfaga
no terminase ninguna (por eso main-contratos no lo lleva). La idea 1 del encargo ya está hecha.

## Cambios

1. **content-index-check: un solo job espera al constructor** (`esperar`, needs: plan). Calcula la misma clave
   `generados-v4-<huella>` que la acción materializar y sondea con `scripts/esperar_cache_main.py` (nuevo
   `PLAZO_COLA_S` del entorno: 600 s aquí, 240 por defecto). Los tres grupos pasan a `needs: [plan, esperar]` con
   `!cancelled()`: si `esperar` se salta o falla, corren y esperan como antes; si se rindió (`hay=false`), construyen
   sin volver a esperar. Sustituye al agregador `content-indexes` (no estaba en el ruleset; el presupuesto de 19 jobs
   de la PR no cambia). Checks obligatorios intactos: siguen siendo `content-indexes (catalogo|general|paginas)`.
   **Ahorro esperado: ~650 min/día** (2/3 de los 1.012 de espera) y dos plazas del cupo menos por PR mientras
   construye la puerta; cuando el constructor está en cola >4 min, antes construían los tres (3×8-15 min).
2. **deploy-pages `indexnow`: la web «antes» es el artefacto del último despliegue en verde**
   (`scripts/indexnow_anterior.py`: `github-pages` + `indexnow-registro-despues`, retención 1 día). Sin artefacto vivo,
   API caída o SHA que no es ancestro, reconstruye como antes; nunca bloquea (job con continue-on-error).
   **Ahorro esperado: ~250-280 min/día.** Además corrige un hueco: con los despliegues coalescidos, `event.before`
   solía ser un commit nunca publicado y sus cambios no se avisaban a IndexNow.

## Descartado (con datos)

- Unir Marcadores de salto de CI / Bypass usado: 40 min de runner al día en total. Marcadores escucha `edited` (la
  puerta no, a propósito) y su nombre es check obligatorio: meterlo en otro workflow cambia disparadores o contexto.
- Paths filters en workflows obligatorios: un check obligatorio que no corre bloquea la PR; ya lo resuelve ci-plan
  (`omitido` con el mismo nombre).
- Selección de contratos por diff en la puerta (3.200 min/día): baja la protección (clase de fallo del ADR 0010).

## Verificado en local

- `pytest` de test_esperar_cache_main, test_content_index_grupos, test_indexnow_anterior (nuevo),
  test_indexnow_no_bloquea_despliegue, test_ci_arquitectura, test_ci_borradores, test_ci_plan, test_ci_fondo,
  test_puerta_sin_duplicados, test_release_readiness_cubiertos, test_workflow_*, test_materializar_generados y los
  cuatro de la norma: verdes. 25 contratos de workflows de la puerta previa: verdes salvo 3 de test_ci_relevante
  con `PermissionError` en el tmp de pytest de Windows (entorno local, no del cambio).
- puerta_previa lista ~170 contratos (>50): el resto lo cubre Actions. Sin actionlint local.
- La ronda GPT High no se pudo hacer: el Edge 9263 no estaba arrancado (ECONNREFUSED); no se abrió otro.

## Pendiente

- Verificar en real tras fusionar: en una PR, `esperar` dura lo que tardaba la espera y los grupos restauran en
  segundos (paso Materializar < 1 min); en main, `indexnow` < 3 min con «antes = despliegue N».
- Mayor ahorro posible (no hecho, ADR propio): mover los tres grupos de content-indexes a required-merge-gate.yml
  con `needs: construir` (mismo name = mismo contexto) en dos fases; quitaría también `esperar` y `plan`.
- Sitewide Reflow en rojo 10/16 runs (~1.000 min/día sin señal): tarea aparte.
- Ronda GPT de crítica cuando el 9263 esté disponible.
