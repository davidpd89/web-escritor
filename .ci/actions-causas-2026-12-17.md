# Por qué una PR pequeña tarda horas en fusionarse: causas medidas (17/12/2026)

Tarea del jefe (17/12, solo medir; no se ha cambiado ningún workflow). Datos: `scripts/ci_tiempos.py` sobre la API de
GitHub (`gh api`), PR fusionadas del 10/12 06:38 al 17/12 06:38 UTC. Tests: `tests/test_ci_tiempos.py` (19, sin red).
Cifras citables (PR, runs, jobs) en [`actions-causas-2026-12-17.json`](actions-causas-2026-12-17.json); inventario completo
de los 107 workflows en [`actions-inventario-2026-12-17.md`](actions-inventario-2026-12-17.md).

## 1. Respuesta corta

- **289 PR fusionadas en 7 días** (276 de agentes/personas, 13 de bots; 163 «pequeñas»: ≤ 10 ficheros, ≤ 300 líneas, sin
  bots).
- **Del último push a la fusión: mediana 46 min, p75 126, p90 211, máximo 2.785** (las pequeñas: 46 / 103 / 211).
- **Desde que la PR estaba lista (primer push o `gh pr ready`) hasta fusionar: mediana 77 min, p75 229, p90 530.** En las
  pequeñas: 68 / 187 / 399 min. **El 26 % de las pequeñas (43 de 163) tarda 3 h o más.** El «3 h» de la queja es el p75,
  no la mediana. (El ADR 0009 daba p50 76,8 y p90 625 para PR pequeñas: coincide.)
- **La mitad del tiempo de espera se pierde antes del último push**: 26.036 de 53.372 min de espera son pushes
  abandonados (48,8 %); en las pequeñas, 11.094 de 27.255 (40,7 %).
- En el último push, **la espera de runner suma más que la ejecución**: en las pequeñas, 45 % del tiempo es espera en los
  niveles 2..n, 10 % espera del primer nivel y 19 % ejecución real de jobs. Ejecución de jobs del camino crítico: mediana
  18 min por PR; espera de runner de los niveles en serie: mediana 24,5 min (p90 de cada job: 25-37 min).
- Cada push dispara **7 workflows y 34-35 jobs** (p90 37): 14 duran < 90 s (40 %), 5 se saltan sin runner y 16 son
  largos. Hay 5 jobs `plan / plan` por push. Total en la semana: 4.648 runs y unos 20.900 jobs en los pushes de estas PR;
  960 runs cancelados por otro push.
- **El check que cierra el camino crítico es `Required merge gate` en 231 de 285 PR (81 %)** y `reflow-sitewide` en 45
  (16 %). La cadena mediana es de 4 niveles (Comprobaciones previas → Construir generados → Contratos/Humo → gate).
- **Main estuvo rojo 3 tramos** en la ventana (14/12 11:40-14:13, 14/12 16:14-19:24, 17/12 03:03-06:28; 153 + 190 + 205 min).
  Ahora está en verde (run 49992255543, `e2d8715`).

## 2. Top 10 causas por minutos perdidos al día

Minutos de reloj que esperaron las PR (no son minutos de runner; las PR esperan en paralelo, así que no se suman a la
capacidad). «Pequeñas» = minutos de las 163 PR pequeñas. Ejemplos: PR (minutos, run). La ejecución real de los jobs
(5.606 min, 801/día, 18 min por PR) es tiempo útil y no se cuenta como pérdida.

| # | Causa | Min total | Min/día | PR | Mediana/PR | Pequeñas | Ejemplos |
|---|---|---|---|---|---|---|---|
| 1 | Espera de runner en los niveles 2..n (plan → matriz → resumen) | 13.217 | **1.888** | 250 | 24,5 | 7.194 | #2357 (218, run 49784131614), #2367 (218, 49788991296), #2371 (202, 49912253830) |
| 2 | Push abandonado: falló y se corrigió con un commit propio | 8.878 | **1.268** | 57 | 76 | 3.910 | #2350 (1.076, 49730393861), #2343 (971, 49725289932), #2369 (613, 49783472297) |
| 3 | Push abandonado con la puerta ya verde: el siguiente fue un merge de main | 6.556 | **937** | 21 | 199 | 3.325 | #2351 (985, 49730708345), #2340 (965, 49725815308), #2359 (839, 49740904713) |
| 4 | Del último check verde a la fusión (auto-merge) | 3.805 | **544** | 14 | 6,7 | 3.756 | #2124 (2.769, 48842063420), #2255 (512, 49227566844), #2256 (216, 49234131205) |
| 5 | Push abandonado: falló y el siguiente fue un merge de main (base vieja) | 3.397 | **485** | 14 | 213 | 918 | #2386 (634, 49845835505), #2379 (408, 49819794221), #2396 (341, 49859513930) |
| 6 | Push abandonado sin fallo, sustituido por otro push (CI cancelada) | 3.091 | **442** | 73 | 29 | 839 | #2182 (237, 49043762287), #2338 (219, 49696159841), #2326 (147, 49646819746) |
| 7 | Espera de runner del primer nivel | 2.794 | **399** | 165 | 11 | 1.562 | #2351 (82, 49920009058), #2349 (68, 49783297053), #2333 (65, 49689790541) |
| 8 | Push abandonado con la CI sin terminar: el siguiente fue un merge de main | 2.285 | **327** | 24 | 62 | 989 | #2336 (295, 49691031705), #2391 (247, 49853514490), #2323 (215, 49647443402) |
| 9 | Push abandonado: falló mientras main estaba rojo | 1.829 | **261** | 7 | 124 | 1.114 | #2265 (527, 49282005044), #2266 (483, 49289988040), #2270 (469, 49292448222) |
| 10 | Run creado pero sin jobs (concurrencia / retraso de GitHub) | 807 | **115** | 48 | 13 | 485 | #2398 (72, 49872888781), #2402 (71, 49927405155), #2333 (42, 49689790541) |
| 11 | Relanzamiento (attempt > 1) | 597 | 85 | 3 | 144 | 144 | #2261 (372, 49306336496), #2282 (144, 49455478759), #2278 (82, 49376085792) |

Lecturas de los datos (no son propuestas):

- **#1 es la suma de esperas de los niveles 2..n**: cada nivel de jobs en serie vuelve a la cola. En las cadenas
  críticas, la espera por job es (mediana / p90 / min totales): `Construir generados` 3,5 / 36,5 / 2.634 (231 veces),
  `Comprobaciones previas` 3,0 / 32,7 / 2.279, `Required merge gate` 2,7 / 25,6 / 1.934, `Contratos Python (2/3)`
  10,3 / 74,5 / 1.837, `(1/3)` 13,8 / 65,8 / 1.698, `(3/3)` 14,7 / 61,1 / 1.225, `Comprobaciones del artefacto`
  33,3 / 90,6 / 955 (21 veces), `Evidencia de publicación (3/3)` 91,5 / 118 / 478. La mediana es baja y el p90 alto:
  son ráfagas de cola, no una espera fija.
- **#2, #5 y #9 son rojos reales o de main**: 57 PR rehicieron un push que falló (mediana 76 min de vida del push
  fallido). 7 PR fallaron durante un tramo de main en rojo.
- **#3, #5 y #8 son merges de main sobre la rama** (59 casos PR-causa, 12.238 min): 30 de los 38 merge commits de las PR de #3 los
  firma `github-actions[bot]`, que es la identidad git local de los trabajadores en este PC (no el botón update-branch);
  4 son de `web-flow`/davidpd89 y 4 del reparador. La causa por la que se actualizó la rama no está en los datos.
- **#4 está dominada por #2124** (2.769 min con el último check verde el 11/12 18:14 y fusionada el 13/12). Sin ella
  quedan 1.036 min en 13 PR.
- **El «tiempo de último push a fusión» no incluye #2, #3, #5, #6, #8 ni #9**: son pushes anteriores. Por eso la
  mediana de último push (46 min) y la de listo → fusión (77 min) difieren.
- **Los 13 bots no explican esto**: suman 1.960 de los 53.372 min (3,7 %), de ellos 503 sin atribuir.

### Tiempo del último push, en las PR pequeñas (16.161 min)

| Tramo | Min | % |
|---|---|---|
| Espera de runner en los niveles 2..n | 7.194 | 45 % |
| Ejecución de jobs del camino crítico | 3.018 | 19 % |
| Cola de fusión (último verde → fusión) | 3.756 | 23 % |
| Espera de runner del primer nivel | 1.562 | 10 % |
| Run sin jobs / rerun / resto | 631 | 4 % |

## 3. Inventario de workflows

Tabla completa (107 workflows, con disparadores, jobs, duración y espera medianas, obligatorio y marcas) en
[`actions-inventario-2026-12-17.md`](actions-inventario-2026-12-17.md). La duración sale de los runs en verde de la
semana y la espera, de los jobs muestreados (todos los del último push de cada PR y los 3 últimos runs de cada workflow
que no es de PR; `n/m` = sin muestra). Resumen:

- **Obligatorios: 7 workflows que corren en cada PR** (el ruleset exige 10 contextos): `required-merge-gate` (14 jobs
  YAML, mediana 49,5 min, espera 5,5), `content-index-check` (4; 35,8; 1,7), `pa11y-baseline` (3; 25,4; 2,4),
  `sitewide-reflow-qa` (4; 41,5; 2,6), `lighthouse-ci` (2 jobs; 14,8; 0,1), `visual-regression-qa` (3; 7,3; 0,0) y `pr-marcadores` (1; 2,5; 2,5). Ninguno
  tiene `paths`: se disparan en todas las PR y el plan decide dentro.
- **Disparados en PR sin necesidad: ninguno desde el 11/12.** Los 21 workflows no obligatorios con runs de PR en la
  ventana los tienen todos del 10/12 (antes de que el ADR 0005 los sacara de la PR). Sí hay disparos «sin necesidad» *dentro*
  de los 7: el plan salta `lighthouse` en 190 de 285 PR (67 %) y `visual` en 182 (64 %), pero `pa11y` (0 de 285),
  `reflow` (0) y `content-indexes` (0) nunca se saltan.
- **Jobs < 90 s que solo ocupan cola** (mediana de duración): `plan / plan` ×5 por push (1.425 en 285 PR),
  `Marcadores de salto de CI`, `Comprobaciones previas`, `Orden de los contratos`, `Required merge gate`,
  `SonarCloud sin suspender` (159), `Construir generados` (140, a veces), y los resúmenes `content-indexes`,
  `pa11y-baseline`, `reflow-sitewide` y `rotation`. Por push: **14 de 35 jobs (41 %)**, con 65 min de espera acumulada
  de mediana (la suma de todos los jobs del push es 177 min; no es camino crítico).
- **Duplicados entre PR y main**: `pa11y-baseline` (785 runs de PR y 119 de main) y `sitewide-reflow-qa` (785 y 142)
  corren completos en las dos. «Contratos en main tras fusionar» (`main-contratos`, 102 runs de main, mediana 29 min, espera
  23 min) repite los contratos de la puerta tras fusionar. **Carga de main**: 285 pushes, **mediana de 9 workflows por
  push (máximo 69)**, 3.717 runs frente a 5.940 de PR. Los jobs muestreados de esos workflows de main esperan una
  mediana de 33,7 min (p90 197) frente a 2,7 (p90 38) en PR (muestras distintas: orientativo). Esperas medianas ≥ 60 min en
  23 workflows de QA de main (`findability-browser-qa` 197, `home-map-interaction-qa` 181, `tools-browser-qa` 175,
  `design-evidence-hardening` 173, `eventos-browser-qa` 154, `identity-public-browser-qa` 156…).
- **Rojos en main que nadie mira** (último veredicto de cada workflow en main; tabla con racha de runs seguidos en rojo):

| Workflow | Runs rojos seguidos | Rojo desde (UTC) | Último verde |
|---|---|---|---|
| reading-growth-simulation | 6 | 11/12 21:26 | 10/12 20:15 |
| reading-failure-resilience | 37 | 12/12 04:09 | 12/12 02:41 |
| assistant-hardening-qa | 11 | 13/12 17:29 | 12/12 16:31 |
| a11y-regressions-browser-qa | 5 | 14/12 21:35 | 12/12 06:54 |
| **recommendations-browser-qa** | 16 | 14/12 22:40 | 14/12 19:24 |
| postdeploy-deep-audit | 14 | 15/12 21:46 | 15/12 15:12 |
| radar-clock-refresh | 7 | 16/12 00:26 | 15/12 20:54 |
| explore-territories-qa | 2 | 16/12 14:26 | 16/12 01:29 |
| navigation-menus-qa | 3 | 16/12 14:26 | 16/12 01:29 |
| weekly-full-audit, atlas-directory-sync, reading-intake-qa | 1 cada uno (1-14 runs en la ventana) | 14-16/12 | – |

  Recommendations browser QA está rojo desde la noche del 14/12 (23:40 en Madrid). Verificado el 17/12: sus últimos
  runs de main son 49963776306 (failure), 49960968531 y 49955866383 (cancelled); y el de reading-failure-resilience,
  49960968381 (failure). La causa de cada rojo no se ha investigado (tarea de medición).

## 4. ¿Qué de lo acordado está activo de verdad?

Comprobado el 17/12 contra `origin/main` (`e2d8715`), el ruleset, los runs de Actions y las tareas programadas de
Windows. «PR» = pendiente de fusión.

| Mecanismo | Estado | Evidencia |
|---|---|---|
| **ADR 0008 F0**: puerta previa local + hook pre-push (`antes_de_push.py`, `puerta_previa.py`) | **Activo y automático**, solo local | `.git/hooks/pre-push` existe y corre en todos los worktrees del PC; no está versionado ni protege a quien empuja desde otro sitio; `SKIP_PREPUSH=1` lo salta |
| **ADR 0008 F1**: controlador de fusión (`merge-controller.yml`) | **A medias, en modo sombra** | `MERGE_CONTROLLER_MODO` sin definir ⇒ `sombra` (decide, no fusiona). 15 runs desde el 16/12 01:08 (3 por cron, 3 `workflow_dispatch`, 5 push y 4 cancelados). El cron `*/10` debería dar 144/día y ha dado 2 el 16/12 y 1 el 17/12. 0 PR con la etiqueta `ready-to-merge`; 15 de 19 PR abiertas tienen auto-merge nativo; `strict_required_status_checks_policy: false`. Criterio de salida (50 fusiones): 0 |
| **ADR 0008 F2**: CI pesada solo en PR listas (borradores) | **Mecanismo activo, poco usado** | `tests/test_ci_borradores.py` y las condiciones de borrador existen. 48 de las 289 PR fusionadas pasaron por `ready_for_review` (17 %); 0 de las 19 abiertas está en borrador |
| **ADR 0008 F3**: despliegue recuperable (`plan/prepare/promote/rollback`) | **Nunca implementado** | `scripts/reparto_workers.py`: 0 menciones de `rollback`/`promote`; sin manifiesto de release |
| **ADR 0008 F4**: promover el artefacto validado | **Nunca implementado** | `deploy-pages.yml` sigue reconstruyendo en el job `build` (`build-public-dist.py`) |
| **ADR 0008 control** `tests/test_ci_arquitectura.py` (CI01-CI08), job CI08 del ruleset, métrica diaria en `.ci/metricas/` | **No existen en main** | Ni el test, ni `.ci/metricas/`, ni el job programado que compare el ruleset y avise por ntfy. `config/ruleset-esperado.json` existe, pero solo lo lee el controlador en sombra |
| **ADR 0009**: puerta rápida y QA pesada tras fusionar (#2366) | **Aceptado, no aplicado** | #2366 abierta y `BLOCKED`. En main no hay `config/checks-requeridos.json` ni `scripts/ci_valor_checks.py` ni `slo_ci` en `config/pulso.json`. El ruleset sigue exigiendo `pa11y-baseline`, `lighthouse` y `reflow-sitewide` (10 contextos) |
| **`presupuesto_jobs`** (presupuesto de jobs de la PR) | **Nunca se ejecuta en main** | Solo existe dentro de #2366 (`pr.presupuesto_jobs` en `config/checks-requeridos.json`, leído por `test_ci_arquitectura`). Ya falló allí: run 49963399283, 22 jobs declarados frente a 21 (job `disparar-controlador`) |
| **ADR 0010**: fusión recalculada contra main (#2410) | **Solo propuesta** | PR #2410 solo de docs; `scripts/fusion_recalculada.py` no existe |
| **Plan por job** (#1724, `ci-plan.yml` + `ci_plan.py`) | **Activo y automático** | Lo usan los 5 workflows de la PR. Salta `lighthouse` en 67 % de las PR y `visual` en 64 %; `pa11y`, `reflow` y `content-indexes` nunca. Cuesta 5 jobs `plan / plan` por push |
| **Carriles de QA** (`ci_content_lane.py`) | **Activo** | Lo invocan `lighthouse-ci.yml` (copia de la base con `git archive`) y los `paths-ignore` de `carcasa-publica-qa` y `cross-engine-smoke`. No he medido su ahorro |
| **`esperar_requeridos.py`** | **Manual** | Existe y tiene test; ningún workflow ni tarea lo llama (solo `AGENTS.md`, scripts y tests). La norma del 16/12 prohíbe esperar |
| **Pulso** (`scripts/pulso.py`, incluido el check `main en rojo`) y **autorreparación** (`night-autorepair`) | **No se ejecutan desde el 11/12** | La tarea programada `web-escritor-autorepair` está **Disabled** (último run 11/12 15:20). `pulso.log` y `pulso-estado.json` se escribieron por última vez el 11/12 15:21. Además el check `main en rojo` tiene `avisar: false` (solo registro) |

## 5. Verificado y límites

- **Comprobado en local**: `tests/test_ci_tiempos.py` (19) más los tres de antes de cada push (`test_reparar_en_origen`,
  `test_check_reading_data_cobertura`, `test_gh_listas`): 64 pasan, 0 fallan. **No comprobado**: la CI remota de la PR
  (en borrador los checks obligatorios salen rojos a propósito, ADR 0008 F2). Datos de 289 PR reales con 11.313 runs y jobs de 2.377 runs. Muestreo manual de casos raros (#2261, #2340, #2124) que corrigió dos fallos del análisis (jobs de runs relanzados con tiempos antiguos).
- **Límites**:
  - La clasificación de pushes abandonados es heurística: «main rojo» = el run falló dentro de un tramo en rojo de
    «Contratos en main tras fusionar»; «base vieja» = falló y el siguiente commit es un merge de main; «update-branch» =
    no falló y el siguiente commit es un merge de main. No se ha leído por qué se actualizó cada rama.
  - Jobs exactos solo del último push de cada PR; los pushes anteriores usan la mediana de jobs por workflow (estimado).
  - Las esperas medianas de los workflows que no son de PR salen de 3 runs por workflow (7 workflows sin muestra).
  - Los minutos son de reloj de cada PR, no de runner. 4 PR de bots (#2067, #2070, #2109, #2321) no tienen jobs
    visibles y quedan como «no atribuido» (503 min).
  - La ventana es de 7 días y puede contener fechas de estrés (carga nocturna, ADR 0008 F1/F2, main rojo del 14/12 y 17/12).
- **Procesos**: sin procesos de la tarea en marcha al terminar. No hay ejecuciones remotas lanzadas por mí. La PR queda en
  borrador por encargo (no `gh pr ready`).

## Sonar 18/12

Causa: Sonar marcaba 5 Path Traversal en `ci_tiempos.main()` (new_security_rating=3) porque `_ruta_segura` usaba `os.path.commonpath`, que no reconoce como saneamiento -> arreglo: mismo patron que #2455 (`resolve()` + `is_relative_to` dentro del repo o la carpeta temporal, `SystemExit` si no) + test con `../` rechazado -> estado Sonar (18/12, API publica, PR 2418): 0 issues abiertas y quality gate OK (security, reliability, maintainability = A; duplicacion 0.0%; hotspots 100%).
