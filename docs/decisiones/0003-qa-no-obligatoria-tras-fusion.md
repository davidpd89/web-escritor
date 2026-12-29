# 0003 — QA de navegador no obligatoria: en la PR solo su propio test, lo compartido tras fusionar

Estado: Aceptada (fase 1)
Fecha: 2026-12-08

## Contexto

- **Cola.** El plan gratuito da 20 jobs simultáneos. Solo 10 checks del ruleset deciden la fusión, y desde #1934 un
  check no obligatorio en rojo no la frena: se arregla después en main.
- **Medido tras el corte del HTML** (check-runs del último commit de cada PR, 08/12):

  | PR | Obligatorios | No obligatorios |
  |---|---|---|
  | #1936 (SEO, amplia) | 14 jobs, 73 min | 135 jobs, 292 min |
  | #1937 (toca workflows) | 22 jobs, 124 min | 75 jobs, 303 min |
  | #1935 (pequeña) | 17 jobs, 58 min | 18 jobs, 34 min |

  El 70-80 % del tiempo de runner de una PR amplia se va en checks que no deciden nada. Lo obligatorio espera
  en cola detrás de ellos: la fusión tarda 1-2 h, cuando el job más largo dura 22-28 min.
- **Causa.** 61 workflows de QA no obligatorios se lanzan con `pull_request` y un filtro `paths`. Ese filtro
  incluye ficheros compartidos (`assets/v1-shell.js` está en 10, `script.js` en 9, `index.html` en 7, más los
  builders), así que una PR amplia los dispara casi todos. Cada job dedica además un 27 % a preparación (checkout,
  materializar los generados, npm, Playwright).
- **Restricciones.** Repositorio personal: no hay merge queue. Un solo desarrollador, sin presupuesto. GitHub no
  deja dar prioridad a unos jobs sobre otros en la cola de los runners alojados.

## Alternativas

1. **No hacer nada.** No cuesta nada. Cada PR amplia sigue tardando 1-2 h y la carga nocturna compite por la
   misma cola.
2. **Partir el disparador de cada workflow** (elegida para la fase 1). En `pull_request` quedan solo sus rutas
   propias (`qa/`, `tests/`, su workflow) y en `push` a main las rutas amplias, con `concurrency` que cancela el
   run anterior de main. Coste: 1-2 h, con un script mecánico y un contrato. Es reversible por workflow. Riesgo:
   una regresión de un fichero compartido se ve justo después de fusionar, no antes. Así ya se tratan hoy los
   rojos no obligatorios.
3. **Etiqueta opcional `qa-completa`** que vuelve a lanzar todo en la PR. Es compatible con la 2 y queda para
   una fase posterior si se echa de menos.
4. **Un workflow `qa-pr` que decida qué suites correr** (dorny/paths-filter o tj-actions/changed-files) y las
   agrupe en pocos jobs. Ahorra preparación, pero cuesta días: hay que reescribir 48 workflows a la vez. Va a la
   fase 2, junto con el productor único.
5. **Productor único + shards + gate `always()`** para lo obligatorio (propuesta de GPT del 07/12). Es el
   siguiente paso grande: construir una vez y repartir. Fase 2.
6. **Pasar todo a nocturno (`schedule`).** Detecta tarde, un día después, y deja a la carga nocturna sin margen.
   Descartada como regla general.

## Decisión

Los 43 workflows de QA de navegador no obligatorios que solo tenían `pull_request` corren en la PR solo cuando
cambian sus propios ficheros, y tras cada fusión en main con sus rutas amplias. Lo obligatorio no cambia.

## Motivo

Quita de la cola de la PR lo que no decide la fusión sin perder la comprobación, que se hace en main minutos
después, en coherencia con la regla de #1934. Es la alternativa más barata y reversible. Prepara la fase 2 sin
mezclar varias piezas en un mismo cambio.

## Consecuencias

- **Fase 1 (esta PR).** 43 workflows partidos (script mecánico, `jobs` idénticos comprobados con YAML).
  - En push, la base de comparación es `github.event.before`: antes era `pull_request.base.sha`, que en push va
    vacío.
  - En main, un push nuevo cancela el run anterior del mismo workflow: el commit nuevo ya contiene el anterior.
  - Cinco workflows que ya tenían `push` o `workflow_run` quedan como estaban (`PENDIENTES` en el contrato).
- **Vigilar.**
  - Los rojos en main de estos workflows. `night-autorepair.py` aún no los vigila todos: entra en la fase 1b.
  - La cola de main tras fusiones seguidas (la `concurrency` las agrupa).
  - Medir los check-runs del último commit en las PR siguientes: objetivo, obligatorios en verde en menos de
    30 min.
- **Fase 1b (esta PR).** `night-autorepair.py` lee de origin/main los workflows con la marca del ADR y repara sus
  rojos como los de `VIGILADOS`. El test `test_todo_qa_partido_lleva_la_marca` exige que lleven esa marca.
- **Fase 1c: esperar a la caché, no construir a la vez.** Comprobado el 08/12: cuando falla la caché
  `generados-v3`, cada job construye por su cuenta. En main-contratos son de 6 a 7 min por job (runs 47949576315 y
  47933847571), y la caché de una PR no se puede restaurar desde main. Una fusión que cambia las fuentes, o la primera
  del día, porque la huella lleva el día, haría construir a la vez a todos los QA que dispare. En la PR ya pasaba lo
  mismo, y en cada push. Solución: un productor dedicado, `generados-main.yml` («Generados en main»), sin filtro
  de rutas y con concurrency por SHA sin cancelar, es el único que construye tras fusionar. En `materializar`, en
  push a main y fuera del productor, si falla la caché se consulta la API (`scripts/esperar_cache_main.py`, con
  `actions: read`): si el productor corre en ese commit se espera hasta 15 min y se restaura su caché; si no hay
  productor, vence el plazo o la API falla, se construye como antes.
  `tests/test_esperar_cache_main.py` exige el nombre, la ausencia de `paths` y el permiso en quien materializa.
- **Fase 2a: en la PR, los checks obligatorios esperan a `construir` de la puerta.** Desde #1939 la puerta
  construye una vez y guarda la caché en `refs/pull/N/merge`, pero pa11y-baseline, lighthouse, sitewide-reflow y
  content-indexes (obligatorios) seguían construyendo cada uno a la vez. El mismo script, con
  `PRODUCTOR=required-merge-gate.yml` y `REF=refs/pull/N/merge`, los hace esperar. Solo quien pide
  `esperar-en-pr: 'true'`: si esperasen los ~45 QA a la vez ocuparían los 20 runners del cupo y `construir` no
  arrancaría hasta que venciera el plazo. El test exige que lo pidan exactamente los cuatro obligatorios.
- **Fase 1d (08/12): en main no se espera con el runner ocupado.** Pasó en main lo que 2a evitaba en la PR: tras
  una fusión, los ~45 QA llenaban los 20 runners esperando al productor, y este (40 s de trabajo) pasaba 22-27 min
  en cola. Cada QA agotaba el plazo y construía (runs 47999875008 y 47992328804). Ahora cada job que materializa
  declara el environment `espera-generados` en push a main (`ci-sin-espera`, sin reglas, en PR y a mano), con
  `deployment: false`. Su wait timer (5 min) hace esperar al job **sin ocupar runner**, el productor arranca
  primero y, al llegar los QA, ya están la caché o el productor trabajando. Descartado que el QA se cancele a sí
  mismo y el productor lo relance: pide `actions: write` en workflows de `pull_request`, y
  `tests/test_workflow_secret_boundaries.py` lo prohíbe con razón. `tests/test_esperar_cache_main.py` exige el
  environment en cada job que materializa en main, salvo el productor y el despliegue.
- **Fase 1e (08/12): tope de 4 QA de main a la vez.** *Sustituida por 0004 (orquestador único) cuando se aplique su P1.* GitHub no da prioridades entre jobs alojados. Sin tope,
  cada fusión lanzaba hasta ~45 jobs de QA y las PR esperaban detrás de ellos 1-2 h. En push a main, cada QA no
  obligatorio entra en uno de 4 grupos de concurrencia de job (`qa-main-carril-1..4`) con `queue: max`
  (changelog del 07/05/2026). Así corre uno por carril y el resto espera en cola, sin runner y sin que uno cancele
  al otro. La `concurrency` de cada workflow sigue cancelando su run anterior en main. Fuera de main el grupo es
  único por run y job, así que no cambia nada. Estos jobs dejan el environment de 1d: si el wait timer cuenta
  después de entrar en el carril, lo ocuparía 5 min sin trabajar. Con el tope, el productor ya encuentra runner.
  Siguen en 1d main-contratos y los shards de pa11y y reflow, porque dan checks obligatorios en la PR.
  `tests/test_esperar_cache_main.py` (`QaEnCarriles`) exige el carril, `queue: max`, que no haya matriz y que no
  haya environment. Coste: un rojo en main se ve más tarde, porque el QA de una fusión pasa a ir en tandas. Si la
  cola de las PR sigue larga, se baja a 2 carriles. Propuesta de GPT (08/12, High con búsqueda web): una matriz
  única de QA de main con `max-parallel: 4`. Los carriles dan el mismo tope sin reescribir 41 workflows y
  conservan sus filtros `paths`.
- **Plazos (29/12): el timeout de cada job cubre la espera entera, construir en frío y su trabajo.** El sitio tarda
  ya 18-33 min en construirse y casi todos los QA tenían 15-50 min: se cancelaban esperando la caché o
  construyendo (runs 52481553647, 52467879939, 52467879881, 52470895616 y 52521431210). Mínimo: 39 min de espera +
  35 de construcción + lo propio, o sea unos 90; sin espera, 50. `PLAZO_S` pasa de 25 a 35 min: con 25 vencía
  antes de que acabara el constructor y el job repetía la construcción. Quien lista el árbol publicado tiene que
  usar la acción `materializar` (Section context, Small UI y Third party lo construían sin caché).
  `tests/test_timeout_cubre_espera_cache.py` lo exige también a los flujos nuevos. Descartado arrancar con
  `workflow_run` tras «Generados en main» (pierde los filtros `paths` y no cubre un productor cancelado) y un job
  de espera aparte (ocupa otro runner y no cubre la construcción en frío). Coste: un cuelgue real se corta más
  tarde; con normalidad no se gastan más minutos, porque el timeout es solo un techo.
- **Fase 2.** Productor único de los generados (artifact) + shards de lo obligatorio + gate `always()`, en
  cuarentena junto a lo actual hasta demostrar paridad.

## Control automático

`tests/test_qa_tras_fusion.py`:
- falla si un workflow con navegador o generados que no da un check obligatorio vuelve a tener una ruta
  compartida en `pull_request`;
- falla si lo compartido no se comprueba en `push` a main;
- falla si queda una entrada muerta en `PENDIENTES`.

`tests/test_workflow_base_ref_dispatch.py` sigue exigiendo una alternativa `||` para los valores que solo
existen en una PR.

## Fuentes

- Medición: check-runs de #1935-#1939 (08/12) e inventario de medianas de 175 jobs (07/12).
- GPT (07/12, High con búsqueda web): productor único, `concurrency` con `queue: max`, sin merge queue en repos
  personales.
- GPT, ronda crítica (08/12, High con búsqueda web). Aprueba la fase 1 y señala riesgos:
  - la caché de una PR no se puede restaurar desde main (comprobado: fase 1c);
  - por encima de 3000 ficheros cambiados, los filtros `paths` pueden no dispararse;
  - `queue: max` (07/05/2026) no se puede combinar con `cancel-in-progress`, y aquí se quiere cancelar.

  Propone además agrupar el QA de main en una matriz con `max-parallel` (fase 2) y la etiqueta `qa-completa`.
- GitHub Docs: [Events that trigger workflows (push, paths)](https://docs.github.com/actions/reference/events-that-trigger-workflows),
  [Control the concurrency of workflows and jobs](https://docs.github.com/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency).
