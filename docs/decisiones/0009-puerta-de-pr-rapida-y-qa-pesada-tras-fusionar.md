# 0009 — Puerta de PR rápida: lo obligatorio se decide por valor medido y la QA pesada corre tras fusionar

Estado: Aceptada (16/12; la parte del ruleset se aplica tras fusionar la PR de workflows)
Fecha: 2026-12-16
Amplía el ADR 0008 (una autoridad de fusión; no lo sustituye) y el 0005 (en la PR solo lo obligatorio).

## Contexto

Orden de David del 16/12: una PR pequeña tarda 2-10 h de creación a fusión (#2344 3,5 h, #2338 7 h, #2328 10,5 h,
#2323 9 h) y la web tiene muchos bugs menores: ese tiempo de CI no está justificado. Aclaración: no hay que volver a
medir ni lanzar PR de verificación; hay meses de runs. Si esas horas cazan fallos reales se valoran; si son checks que
siempre salen verdes, se quitan, se optimizan o se cambia la arquitectura. Todo automático.

Los ADR 0003, 0004, 0005 y 0008 (F1 y F2) atacaron la cola y la fusión; el ADR 0008 dejó los ~20 jobs obligatorios en
cada PR. Hoy ninguna PR abierta está en borrador, así que F2 no ahorra nada. Esa es la causa que queda.

## Datos (`scripts/ci_valor_checks.py`, solo runs existentes, 60 días hasta el 16/12)

23.639 runs de PR de los 7 workflows obligatorios; JSON completo en `.ci/valor-checks-2026-12-16.json`.
Definiciones: **real** = el check salió rojo, la PR cambió de commit y después pasó; **no visto por la puerta** = real en
un commit donde ni la puerta ni `pr-marcadores` estaban rojos; **flake** = un rerun o un run posterior sin cambios lo puso
verde; cancelado = cancelado o timeout; «sin jobs» (136 eventos de PR en los que los 6 workflows fallaron sin crear
ningún job) no cuesta nada ni caza nada.

| Check (workflow) | Runs | Duración p50/p90 (min) | Cola p90 | Min de job (est.) | Rojos reales | No visto por la puerta | Flake | Cancelados | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| Puerta (`required-merge-gate`, 11 jobs) | 3.984 | 24 / 79 | 24 | 64.100 | 485 | 484 (frente a marcadores) | 14 | 1.300 (33 %) | **Se queda**: es lo que más caza |
| content-indexes ×3 | 3.650 | 14 / 48 | 26 | 24.000 | 215 | 76 | 2 | 641 | **Se queda**; optimizar (caché del build, ADR 0008 F4) y revisar con la métrica |
| Regresión visual (1 job) | 3.652 | 4 / 32 | 20 | 2.300 | 56 | 37 | 14 | 339 | **Se queda**: 1 job, 1 % de los minutos |
| `pr-marcadores` | 1.402 | 1 / 11 | 10 | 140 | 3 | 2 | 0 | 161 | **Se queda**: segundos |
| Pa11y (4 shards) | 3.650 | 14 / 58 | 37 | 22.000 | 36 | 21 | 3 | 628 | **Sale** a main + noche |
| Lighthouse | 3.652 | 8 / 36 | 24 | 4.500 | 6 | 2 | 2 | 418 | **Sale** a main + noche (6 rojos en 60 días) |
| Reflow sitewide (8 shards) | 3.649 | 33 / 108 | 38 | 91.600 | 95 | 56 | 2 | 871 | **Sale** a main + noche, con riesgo vigilado (abajo) |

Lecturas:

- **No son los flakes** (14 reruns en la puerta, 1-3 en el resto): son la cola de runners (p90 de 20-38 min en todos) y los
  runs cancelados por pushes repetidos (33-40 % de la puerta). Reintentar o relanzar no ataca nada de esto.
- **Reflow, Pa11y y Lighthouse son el 57 % de los minutos de job** (118.100 de 208.700) y el reflow es, con 33/108 min,
  más lento que la puerta: es el camino crítico de cada PR. Lighthouse: 6 rojos reales en 60 días y 2 que nadie más vio.
- El valor marginal de reflow y Pa11y existe (56 y 21 commits en 60 días) pero cuesta 2.200 y 1.000 min de runner por cada
  uno; el de visual, 40.
- Jobs de la puerta con rojos reales: contratos Python (1/3, 2/3, 3/3, subrayado), comprobaciones del artefacto, humo
  del catálogo, Sonar. Todos se quedan. `Evidencia de publicación (2/3)`: 0 rojos en 45 días; candidata a pasar a
  «Contratos en main» en el siguiente ciclo, cuando la métrica confirme los 60 días.
- Cobertura de los rojos de **main** (281 runs rojos en 60 días): la mayoría son QA que ya corre solo tras fusionar
  (Recommendations browser QA 81, resiliencia del catálogo 41, enlaces externos 29, auditoría post-despliegue 24); ningún
  check de PR los habría evitado. Los que sí: «Contratos en main tras fusionar» (9, fusiones cruzadas: lo evita el
  controlador con strict) y Sitewide Reflow QA (14: ya corría en main con presupuesto completo).
- Tiempo de creación a fusión de las PR pequeñas (≤ 10 ficheros, ≤ 300 líneas, sin bots; 600 de 1.148): **p50 76,8 min,
  p90 625,5 min**.

## Decisión

1. **Puerta de PR = lo que caza y cuesta poco.** Obligatorios: `Required merge gate`, `public-artifact-contract`,
   `Marcadores de salto de CI`, `Compare against committed baselines` y los tres `content-indexes`. La lista vive en un
   único fichero, `config/checks-requeridos.json`. Se quitan del ruleset `lighthouse`, `pa11y-baseline` y
   `reflow-sitewide`: declaran 21 jobs por PR en vez de 30 y ~23 min de job por run en vez de ~56 (−58 %).
2. **QA pesada tras fusionar.** Pa11y, Lighthouse y reflow corren en `push` a main y cada noche (03:17, 03:32, 03:47),
   con un grupo de concurrencia común: un run activo que no se cancela y, como mucho, uno pendiente (el último commit).
   Un rojo en main entra en la autorreparación y en el pulso que ya existen (`scripts/main_verde.py`,
   `main_rojo` de `config/pulso.json`); el despliegue no espera a la QA pesada.
3. **Transición sin atascar la propia PR.** Mientras el ruleset siga exigiendo los tres contextos, sus workflows conservan
   `pull_request` y `scripts/ci_plan.py` (que se lee de la base) les da `run=false` según `pr.suites_ci_plan`: terminan en
   segundos. Tras fusionar, `python scripts/ruleset_aplicar.py --aplicar` quita los contextos del ruleset; después se vacía
   `transicion` y se retira `pull_request` de esos workflows (lo exige el contrato). Primero los workflows, luego el
   ruleset: al revés, las PR esperarían un check que ya no existe.
4. **Controlador de fusión** (ADR 0008 F1, #2350) en modo real con la etiqueta `ready-to-merge`. **Strict** en el ruleset
   solo cuando el controlador esté en modo real y los auto-merge nativos estén vacíos (21 PR abiertas); ver riesgos.
5. **Revert automático: no en esta fase.** Un rojo de main se atiende con la autorreparación. El revert por el controlador
   exige un fallo determinista de build, enlaces o páginas rotas, un commit culpable identificado, revert sin conflictos
   y que el tip de main no haya cambiado; se diseña con los datos de la métrica, no antes.

## Control automático (nada que recordar)

- `tests/test_ci_arquitectura.py`: el ruleset esperado = `pr.requeridos`; cada obligatorio lo da un workflow de
  `pr.workflows`; solo esos workflows (más los transitorios) escuchan `pull_request`; la QA pesada tiene `push` a main,
  `schedule`, grupo `main`/`noche` y no cancela fuera de la PR; ningún obligatorio es QA pesada; presupuesto de 22 jobs
  declarados (21 + `disparar-controlador`, ver nota); el SLO del pulso coincide con el fichero.
- El job `previa` de la puerta ejecuta la copia de `origin/main` de ese test contra los ficheros de la PR
  (`CI_ARQ_ROOT`): una PR no puede aflojar a la vez la política y su test.
- `config/ruleset-esperado.json` (CI08) lleva la lista nueva; `scripts/ruleset_aplicar.py` aplica exactamente ese fichero.
- Métrica diaria en el pulso (`slo_ci` en `config/pulso.json`, medida con `scripts/ci_valor_checks.py`): SLO de PR pequeña
  de creación a fusión **p50 ≤ 30 min y p90 ≤ 60 min**; avisa si se incumple dos días seguidos y si un check posterior a
  la fusión pasa 30 días sin cazar nada (para revisarlo o quitarlo). `tests/test_ci_valor_checks.py`.
- Lección `ci-pesada-en-la-pr-sin-valor-medido` en `config/lecciones.json`.

## Alternativas

- **Dejar reflow en la PR con una muestra (24-40 páginas), como recomienda GPT** (`.ci/jefe15-gpt-ci-2026-12-16.txt`):
  es el riesgo principal de la decisión. Hoy la PR ya audita una muestra de reflow y aun así main registró 14 runs rojos
  de reflow en 60 días. Se aplaza a un dato: si la métrica muestra rojos de reflow en main que una muestra de PR habría
  visto, se añade un job `reflow-smoke` de un shard al fichero de configuración (una línea y su contrato).
- **Quitar también content-indexes**: 76 commits que nadie más vio en 60 días; se queda.
- **Filtrar por rutas / pruebas por impacto**: los commits que rompen reflow, Pa11y o visual tocan scripts de build
  (22 de 32 en reflow), CSS/JS y HTML a la vez; el filtro no los separa (consistente con el 1,1 % del ADR 0008).
  La alternativa útil es el impacto sobre el HTML generado (manifiesto de plantillas y hashes), que va con F4.
- **Adoptar Kodiak** (gratis en cuentas personales según GPT, sin verificar): el controlador propio ya existe y está en
  sombra (ADR 0008, «Decisión al aceptar»); se reabre solo si falla los criterios de F1.
- **Runners propios o más runners**: el uso medio es de ~3 de 20 runners; el problema son las ráfagas y la duplicación de
  trabajo, no la capacidad media.

## Consecuencias, riesgos y cómo se vigilan

- **Reflow y Pa11y detectan las regresiones tras fusionar**: ~1 al día de reflow según los datos. Se recoge con la
  autorreparación; el pulso avisa de un main en rojo. Mitigación decidida por datos (ver Alternativas).
- **Cola serial con strict**: capacidad = 60 / p50 de la puerta ≈ 2,5 fusiones por hora (puerta de 24 min). Con ~19 PR por
  día la media cabe, los picos no. Por eso strict va después del controlador real y se revisa con el SLO; la puerta debe
  bajar (build y contratos son su camino crítico: 6,7 + 11,5 min) con el artefacto único (ADR 0008 F4).
- **Coalescer no revisa cada commit**: un fallo introducido por A y corregido por C puede no verse nunca en main. Aceptado
  para QA no bloqueante; build, enlaces y contratos siguen en la puerta y en «Contratos en main tras fusionar».
- **Fusión con `GITHUB_TOKEN`** no dispara los workflows de push de main: el controlador real usa el token de la App
  (ya previsto en `merge-controller.yml`).
- **Una PR de workflows no se mide con la medición de la anterior**: el «después» sale de la métrica diaria, no de PR de
  verificación.

## Fuentes

Consultadas el 16/12/2026. La respuesta completa de GPT High (con su búsqueda web) está en
`.ci/jefe15-gpt-ci-2026-12-16.txt`; solo se citan las fuentes de las que depende una decisión.

- Datos propios: `.ci/valor-checks-2026-12-16.json` (`scripts/ci_valor_checks.py --dias 60 > ...`), `.ci/samuel52-medir-actions-2026-12-15.md`.
- GitHub, concurrencia (un activo y un pendiente):
  https://docs.github.com/en/actions/writing-workflows/choosing-what-your-workflow-does/control-the-concurrency-of-workflows-and-jobs
- GitHub, los eventos disparados con `GITHUB_TOKEN` no lanzan otros workflows:
  https://docs.github.com/en/actions/security-for-github-actions/security-guides/automatic-token-authentication
- GitHub, merge queue solo en organizaciones:
  https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue
- Referencias de proyectos (de GPT; no verificadas una a una, solo contexto): Docusaurus con Lighthouse y Argos en PR
  (https://github.com/facebook/docusaurus), MDN content con build y diff por PR (https://github.com/mdn/content),
  accesibilidad ampliada nocturna y no bloqueante en microsoft/omnichannel-chat-widget, Rust bors
  (https://github.com/rust-lang/bors), Kubernetes Tide (https://docs.prow.k8s.io/docs/components/core/tide/) y Kodiak
  (https://kodiakhq.com). GPT no encontró un precedente de un catálogo estático que mueva juntos Pa11y, Lighthouse y
  reflow a post-merge: la decisión descansa en los datos propios, no en el precedente.
- Corrección propia del análisis: el primer cómputo agrupaba los runs sin la rama de la PR (`pull_requests` llega vacío en
  los runs de PR cerradas) y daba «real» a cualquier verde posterior; el script agrupa por rama
  (`tests/test_ci_valor_checks.py::test_la_rama_separa_las_prs`).

**Nota 17/12: presupuesto 21 → 22.** #2350 (ADR 0008 F1) añadió a `required-merge-gate.yml` el job
`disparar-controlador`, que lanza `merge-controller.yml` en main con `workflow_dispatch` al cerrar la puerta en verde.
No se pliega como paso de otro job: necesita `needs: required-merge-gate` (el controlador debe ver la puerta ya
cerrada) y es el único job con `actions: write`, aislado a propósito (`tests/test_merge_controller.py`,
`tests/test_workflow_secret_boundaries.py`). Cuesta un job de 2 min solo con la puerta en verde, sin checkout.

**Nota 17/12 (2): presupuesto 22 → 19 y tope de la puerta.** La espera de runner en los niveles en serie de la puerta es
la causa nº 1 del tiempo de fusión (#2418: 1.888 min/día). `previa`, `orden` y `construir` (6, 25 y 49 s de p50) son
ahora un solo job de nivel 1, y Sonar (6 s) un paso al final de `Evidencia de publicación (3/3)`: la puerta pasa de 14
a 11 jobs y de 5 a 4 niveles, sin cambiar ningún check obligatorio. `pr.puerta` en `config/checks-requeridos.json` fija
el tope de jobs y de niveles y el p50 de cada job (`scripts/puerta_jobs.py`); `tests/test_ci_arquitectura.py` exige
un comentario `# corto: <motivo>` en todo job de menos de 90 s. Datos y cuentas: `.ci/puerta-jobs-cortos-2026-12-17.md`.

## Cambio de política de CI en dos PR (17/12)

Regla: cambio de política de CI en dos PR: 1) el test acepta antiguo y nuevo, 2) el cambio de workflow; ver ADR 0009.

La puerta ejecuta `tests/test_ci_arquitectura.py` de `origin/main` contra los ficheros de la PR, así que una PR no puede
cambiar a la vez la política y su test (medido: #2426, run 50007986294, falló «Comprobaciones previas» al quitar
`pull_request` de la QA pesada). Patrón expandir/contraer: la primera PR amplía el contrato para aceptar el estado
actual y el nuevo; cuando está en main, la segunda cambia los workflows; opcionalmente una tercera retira el estado viejo
del contrato.

## Actualización 2026-12-23 (decisión de David: velocidad)

El ruleset 21661257 exige **solo dos** checks: `Marcadores de salto de CI` y `public-artifact-contract`.
`Required merge gate` se quitó **a propósito** para que las PR entren rápido; la QA pesada corre de noche y en main,
y lo que salga se corrige todo junto. Fuente de verdad: `config/checks-requeridos.json` (`pr.requeridos`) y
`config/ruleset-esperado.json`. Si el controlador de fusión dice «checks quitados», compara con estos dos ficheros
antes de investigar: no es un fallo, es esta decisión.
