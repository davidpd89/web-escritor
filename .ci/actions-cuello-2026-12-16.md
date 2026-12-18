# Cuello de Actions — 16/12/2026 (jefe, tarea agrupada)

Rama `jefe/actions-cuello`. Congelación de CI anulada; se respetan los ADR 0008 y 0009. No se tocan #2345, #2331 ni Cloudflare.

## 1. Medida (antes), 09/12 12:00Z → 16/12 12:00Z

Script nuevo: `python .ci/medir-actions-7d.py --dias 7 --hasta 2026-12-16T12:00:00Z` (solo lectura, ventanas de 3 h
porque la API corta en 1000 runs por consulta; el viejo `.ci/medir-ci.py` solo ve 300 runs).

- **Volumen:** 10.962 runs y ~302.000 min de reloj de run (suma; incluye la cola entre jobs, no son minutos facturados).
- **Top por minutos:**

  | Workflow | Runs | Min | % | Cancelados |
  |---|---|---|---|---|
  | Sitewide Reflow QA | 863 | 40.924 | 13,5 | 200 |
  | Required merge gate | 719 | 40.642 | 13,5 | 244 |
  | Check content indexes | 718 | 30.312 | 10,0 | 176 |
  | Pa11y | 850 | 28.794 | 9,5 | 137 |
  | Lighthouse CI | 726 | 14.249 | 4,7 | 105 |

- **Push → veredicto de la puerta (PR):** p50 41,5 min, p90 169,6 min y máx. 570 min. 700 runs: 242 cancelados y 117 rojos.
- **Cola frente a ejecución (suma de los jobs de cada run de la puerta):** cola p50 70 / p90 520 min; ejecución p50 75 /
  p90 93 min.
  - Por job (cola p50/p90 → ejecución p50): Contratos Python 7/46 → 12; Evidencia 7/59 → 6; artefacto 7/46 → 9;
    Construir 2/25 → 6,5.
  - **Por qué tarda 42 min:** el camino crítico tiene tres etapas en serie (previas → construir → contratos/evidencia). Cada una espera
    ~7 min p50 de cola y la más larga ejecuta 12 min.
  - Hay que atacar la cola (runners ocupados), no la ejecución.
- **Sin filtro de rutas** en push/pull_request: 11 disparadores.
  - Casi todos son obligatorios y no pueden llevar `paths` (el check no llegaría nunca): content-index, lighthouse,
    pa11y, reflow, visual, marcadores y puerta en PR.
  - El resto, por diseño: deploy-pages, generados-main, main-qa y bypass-usado en push.

## 2. Cambios

### a) docs-only sin reflow, Pa11y ni Lighthouse → PR con este informe

- `paths-ignore` no sirve: los tres son checks obligatorios del ruleset.
- El plan por job (`scripts/ci_plan.py`) ya los salta sin runner: comprobado en #2384, con plan `run=false` y shards `skipped`.
- **Pero había un bug:** `ci_plan.py`, `ci_relevante.py` y `ci-select-reflow.py` calculaban `git diff BASE HEAD` (dos puntos).
  - BASE_SHA es la punta de main al llegar el evento, así que todo lo que main avanzó desde que se abrió la rama contaba como
    cambio de la PR: cargas del catálogo, CSS de otras PR.
  - `ci_content_lane.py` ya usaba tres puntos.
- **Medido:**
  - 29 de las 355 PR creadas en la ventana son solo `.ci/`, `docs/` o `*.md`. Aun así, cinco de ellas lanzaron suites
    completas: #2309, #2312, #2313, s24-informe-final y plan-portadas-crema. En los logs, el plan cita
    `assets/reading-catalogue.css` y `atlas-literario/index.html`, que la PR no tocaba.
  - En una muestra de 56 planes de PR, 7 de los 45 `run=true` citaban **solo** ficheros ajenos a la PR (Lighthouse: 6 de 18).
  - En las 29 PR de docs, reflow, Pa11y y Lighthouse gastaron ~595 min de job (~485 de shards completos).
  - El bug afecta a cualquier PR atrasada respecto a main, no solo a las de docs.
- **Arreglo:** diff de tres puntos (`BASE...HEAD`) en los tres scripts.
  - El plan corre la copia de la base, así que el efecto empieza en las PR posteriores a la fusión.
  - Test nuevo `tests/test_ci_diff_tres_puntos.py` con un repo git real en el que main avanza tras abrir la rama. Falla
    sin el arreglo (3/3) y pasa con él.
- Puede convivir con #2366 (ADR 0009, que saca esas suites de la PR): toca `ci_plan.py` en otro bloque. El arreglo
  sigue valiendo para content-indexes y visual, que se quedan en la PR.

### b) P0 de GPT: quitar el environment `espera-generados` → NO en esta sesión (decisión con cifra)

- **Medido en 220 runs de «Contratos en main tras fusionar» (push):**
  - El job espera p50 5,8 / p90 18,2 min antes de arrancar (5 son el wait timer, sin ocupar runner).
  - Materializar tarda p50 0,1 y p90 7,0 min (148 de 510 jobs pasan de 3 min).
  - Push → veredicto: p50 28,6 min.
- El environment funciona para lo que se puso (ADR 0003, fase 1d): que los QA de main no llenen los 20 runners
  esperando al productor.
- **No está en el camino de la PR.** El cuello medido es la cola de la puerta, que el ADR 0009 (#2366) y este arreglo
  atacan.
- Pasarlo a `needs` + artefacto obliga a juntar productor y consumidores en un workflow (o `workflow_call`). Es la fase
  F4/F5 del ADR 0008, «solo si hay un cuello de botella medido». Además chocaría con #2366, que reescribe la concurrencia
  de Pa11y y reflow en main.
- Se reevalúa cuando se fusione #2366, con `.ci/medir-actions-7d.py`.

### c) content-indexes no gasta el timeout esperando la caché → ya resuelto por #2322 (fusionada 15/12 22:38Z)

- **Antes de #2322:** 2.210 jobs; Materializar p50 1,9 / p90 13,6 / máx. 35,2 min; 9 cancelaciones de 38 min o más.
- **Después:** 373 jobs; Materializar p50 0,1 / p90 0,2 min; ejecución p90 de 20,5 a 13,5 min.
- **Las 2 cancelaciones largas posteriores** (run 49731878984) no son la caché: los jobs tienen 0 pasos, nunca tuvieron
  runner y los canceló la cola o un push nuevo.
- No hace falta PR. La línea de #2311 ya no está en PENDIENTES de main (#2311 se fusionó el 16/12 a la 01:44Z).

## 3. Verificación

- Puerta local con `--basetemp` propio: 96 tests aprobados.
  - Incluye los tres tests obligatorios (`tests/test_reparar_en_origen.py`, `tests/test_check_reading_data_cobertura.py`
    y `tests/test_gh_listas.py`), el test nuevo y los de ci_plan, ci_relevante, ci-select-reflow, borradores,
    content_index_grupos y visual.
- **No corrido en local:** `test_git_rutas_nul.py::TrinqueteTest`. Necesita materializar los generados (worktree
  parcial) y falla igual sin el cambio; queda para la CI. El cambio sigue leyendo rutas con `-z`.

## 4. Pendiente

- **Después:** repetir `python .ci/medir-actions-7d.py --dias 3` hacia el 19/12. Mirar el % de planes `run=true` con solo
  ficheros ajenos (debería ser 0) y los minutos de reflow, Pa11y y Lighthouse en PR.
  - Script de muestra: `C:/tmp/wtcuello/plan_falsos.py` (temporal, no está en el repo).
- **b)** Reevaluar tras #2366.
- **Cola de fusión:** el controlador del ADR 0008 F1 (#2350).
- **PENDIENTES:** la línea «Medir otra vez la CI» (hook pre-push) es de #2384 y no se toca aquí.
