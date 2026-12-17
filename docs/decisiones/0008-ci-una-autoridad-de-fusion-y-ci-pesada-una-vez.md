# 0008 — Una sola autoridad de fusión, CI pesada una vez por PR lista y despliegue recuperable

Estado: Aceptada (15/12, con dos ajustes al aplicarla: ver «Decisión al aceptar»)
Fecha: 2026-12-15
Amplía el ADR 0005 (en la PR solo corren los checks obligatorios); no lo sustituye.

## Contexto

Medido del 08/12 al 15/12 (`.ci/samuel52-medir-actions-2026-12-15.md`):

- 6.988 runs y 75.040 min de job en la semana. La puerta (`Required merge gate`) tiene una mediana de 35 min y un p90
  de 76 min. Los jobs duran 14-17 min; el resto del tiempo es la serie de jobs y la espera en cola.
- La cola de runner tiene un p90 de 14,7 min y picos de 90 min: un gate creado a las 16:47 no arrancó hasta las 18:19.
- El 15 % de los minutos se va en runs cancelados por pushes nuevos a la misma PR. Filtrar por rutas solo ahorraría
  un 1,1 %.
- Cada PR exige unos 20 jobs (puerta 9, content-indexes 3, Pa11y 4, reflow 2, Lighthouse y visual). La cuenta tiene
  20 runners para todo. Con 3-5 agentes empujando a la vez, el techo real es de unos 4 pushes de PR por hora.
- Hay hasta 18 PR abiertas a la vez. Algunos cambios pequeños pedidos por la mañana seguían sin fusionar 12 h después.
- El 25/11 y otra vez en diciembre, dos PR verdes por separado se fusionaron con un minuto de diferencia y dejaron main
  en rojo. No hay cola de fusión: la nativa de GitHub no existe en repos de cuenta personal, y el ruleset tiene
  `strict_required_status_checks_policy: false`.
- Despliegue (`deploy-pages.yml`):
  - vuelve a construir el sitio en vez de promover el artefacto validado;
  - despliega varios Workers uno tras otro con `reparto_workers.py`;
  - no tiene rollback: si se corta a medias, el sitio queda servido por dos generaciones distintas.
- Lo que ya está hecho y no hay que repetir:
  - cancelación por PR en los 7 workflows de PR (`concurrency` con `cancel-in-progress` en `pull_request`);
  - solo los checks obligatorios en la PR (ADR 0005);
  - puerta previa local (`scripts/puerta_previa.py`);
  - hook pre-push con 3 tests.
- Parches anteriores que no resolvieron el problema: rutas por workflow (ADR 0003), orquestador de QA en main
  (ADR 0004), carriles, normas escritas para los agentes y lotes `lote/*` a mano. Todos atacaban síntomas.

**Causa estructural.** La CI pesada corre en cada push intermedio de cada PR, no una vez por candidato final. Y no hay
nadie que decida el orden de fusión: auto-merge nativo con strict desactivado. Lo primero llena la cola y lo segundo
rompe main, y un main en rojo vuelve a llenar la cola.

## Alternativas

1. **No hacer nada.** Sigue el techo de ~4 pushes por hora y las roturas por fusiones cruzadas. Descartada.
2. **Activar strict sin cola.** Cada fusión deja desactualizadas las demás PR. Con 18 abiertas, son 18 actualizaciones
   y 18 × 20 jobs por fusión. Fue la razón para quitarlo. Descartada si va sola.
3. **Mergify (plan Open Source, 0 $).** Tiene cola serial y lotes. Pegas:
   - no está confirmado que funcione entero en una cuenta personal;
   - pide escritura en contents, workflows y pages;
   - recomienda tenerlo en bypass del ruleset, con lo que GitHub deja de ser la última barrera.

   Solo se aceptaría tras una prueba en un repo público desechable de la misma cuenta.
4. **Otras colas** (Trunk, Aviator, Graphite, Kodiak, bors-ng, Prow/Tide):
   - bors-ng está archivado;
   - Prow es desproporcionado para un repo;
   - Kodiak no serializa con validación del candidato;
   - el resto tiene planes de pago o pensados para organizaciones.
5. **Controlador de fusión propio en serie** (un workflow, sin bypass de checks), con strict activado. Como solo se
   actualiza la PR que va primera en la cola, strict deja de multiplicar la CI.
6. **Runners self-hosted en el PC.** El repo es público y aún no se ha reducido la demanda. Descartados por ahora.
7. **Migrar a R2 o a Cloudflare Pages.** Pages tiene el mismo límite de 20.000 ficheros. R2 cambia el modelo de coste
   (unos 4,5 $/mes en escrituras con una release diaria completa). Descartados por ahora.

## Decisión

Cuatro piezas independientes, en este orden:

1. **CI pesada solo en PR listas.**
   - Los agentes abren la PR en borrador.
   - Mientras es borrador, en `pull_request` solo corre la previa rápida, en un job de 2-3 min.
   - Los jobs pesados de los 6 workflows obligatorios pesados no corren en borrador y los workflows escuchan
     también `ready_for_review` y `converted_to_draft`.
   - En borrador el check obligatorio **falla** a propósito, no se salta (ver «Decisión al aceptar»).
   - El agente marca la PR como lista (`gh pr ready`) cuando ha terminado.
2. **Una sola autoridad de fusión, en serie.**
   - Se usa Mergify si supera la prueba de la fase 1. Si no, un controlador propio
     (`.github/workflows/merge-controller.yml` + `scripts/merge_controller.py`) con:
     - arranque por eventos: `push` a `main` y `workflow_dispatch`, que lanza el job final de la puerta
       (`required-merge-gate.yml`, `gh workflow run merge-controller.yml --ref main` con `GITHUB_TOKEN`, que sí crea
       runs por `workflow_dispatch`; `actions: write` solo en ese job). No se usa `workflow_run`
       (`tests/test-workflow-run-solo-main.py` lo veta sin `branches: [main]`) ni `pull_request_target`;
     - un `schedule` cada 10 min, solo para reconciliar (GitHub descarta cron con Actions cargado);
     - `concurrency: queue: max`.
   - En cada ejecución el controlador:
     - vuelve a consultar el estado real en GitHub;
     - toma la PR lista más antigua (la nocturna tiene preferencia en su ventana);
     - la actualiza con merge, no con rebase, para no cambiar los commits del bot nocturno;
     - espera a sus checks;
     - fusiona con `gh pr merge --squash --match-head-commit <sha>`, sin `--admin`.
   - Se activa strict en el ruleset.
   - Se desactiva el auto-merge nativo: los agentes y la carga nocturna piden la fusión con la etiqueta
     `ready-to-merge` en vez de `gh pr merge --auto`.
   - Sin lotes hasta que la ocupación del integrador pase del 80 % de forma sostenida.
3. **Despliegue recuperable** (sin orquestador nuevo; se amplía `reparto_workers.py`):
   - operaciones `plan`, `prepare`, `promote` y `rollback`;
   - un manifiesto de release persistido fuera del runner antes de tocar producción, con versiones anteriores y
     nuevas por Worker, rutas y DNS;
   - `wrangler versions upload` y, después, `versions deploy`;
   - estados `PREPARED`, `PROMOTING`, `VERIFYING`, `COMMITTED`, `ROLLING_BACK` y `RECOVERY_REQUIRED`;
   - el siguiente despliegue recupera primero cualquier release incompleta;
   - tras desplegar se comprueba cada partición, no solo la portada.
4. **Promover el artefacto validado.**
   - El despliegue publica el artefacto de la integración en main, identificado por el árbol git, el hash de las
     entradas, la fecha de generación y el hash del artefacto. No reconstruye nada.
   - Si hay varias releases pendientes, publica solo la última válida.

Se aplaza hasta que una medida lo justifique: lotes con bisección, mapa de impacto detallado, router de versiones
(Version Overrides), R2, generación incremental y runners propios. Cuando llegue la selección por impacto, tendrá
solo tres perfiles (documentación / datos aislados / todo lo demás) y una paridad en sombra de al menos 200 casos.

## Motivo

- El ahorro grande sale de no ejecutar 20 jobs por cada push intermedio y de no romper main. Afinar rutas no lo da:
  solo ahorraba un 1,1 %.
- Una cola en serie con strict es lo que hace la cola nativa de GitHub con `batch_size: 1`. Aquí hay que montarla
  porque la cuenta es personal.
- Se adopta antes de desarrollar: primero Mergify; el controlador propio es lo mínimo y se apoya en las protecciones
  de GitHub en vez de reimplementarlas.
- El despliegue ya reparte bien entre Workers. Lo que le falta es poder recuperarse a medias, no otra arquitectura.

## Consecuencias

Fases, cada una con su criterio de salida medido. Ninguna quita checks obligatorios.

| Fase | Qué | Salida |
|---|---|---|
| F0 (1 día) | Previa rápida y preflight local con los 5 fallos rápidos más frecuentes; medir la línea base diaria | Fallos de la puerta detectables en local < 10 % de los rojos durante 7 días |
| F1 (2-3 días) | Prueba de Mergify en un repo desechable; si falla, controlador propio en sombra (decide, no fusiona) y después real; strict activado; agentes y carga con la etiqueta | 50 fusiones seguidas por el controlador, 0 roturas de main por fusiones cruzadas, 3 cargas nocturnas correctas y todos los casos borde probados |
| F2 (1-2 días) | Borradores sin CI pesada | Minutos cancelados ≤ 5 %; puerta p90 ≤ 30 min; un cambio pequeño fusionado con p50 ≤ 30 min y p90 ≤ 60 min |
| F3 (2-3 días) | Despliegue recuperable en `reparto_workers.py` | 3 fallos provocados (incluido un corte a medias) recuperados en < 10 min |
| F4 (1-3 días) | Promover el artefacto | 10 releases seguidas con árbol y hash coincidentes y sin reconstruir |
| F5 | Solo si hay un cuello de botella medido | Mejora cuantificada |

Casos borde que el controlador tiene que superar:

- la PR se actualiza durante la validación, o main avanza;
- conflicto;
- check rojo o cancelado;
- el controlador se interrumpe justo después de fusionar;
- la PR se cierra o vuelve a borrador;
- el bot nocturno añade commits;
- la API de GitHub falla (nunca cuenta como éxito);
- el ruleset cambia (se detienen las fusiones);
- dos PR verdes pero incompatibles.

Costes y riesgos:

- La latencia de una PR pasa a depender de su puesto en la cola.
- Una PR olvidada en borrador nunca corre la CI pesada.
- Mientras dure la migración, conviven dos vías de fusión. Hay que vaciar los auto-merge nativos pendientes antes de
  apagarlo.
- Volver atrás: apagar el controlador, desactivar strict y volver a activar el auto-merge. Las ramas y PR no cambian.

## Control automático

Ocho grupos de contratos en un único evaluador (`tests/test_ci_arquitectura.py`), más `actionlint` para la sintaxis:

- **CI01 Disparadores:** ningún workflow nuevo con `pull_request` ni con `push` a main pesado sin estar en la lista
  autorizada (amplía `tests/test_pr_solo_obligatorios.py`).
- **CI02 Puerta:** los jobs pesados de los 7 obligatorios llevan la condición de borrador. Ningún check obligatorio
  puede quedar saltado fuera del borrador, y no hay nombres de check duplicados.
- **CI03 Concurrencia:** todo workflow de PR cancela por PR, con el nombre del workflow en el grupo.
- **CI04 Capacidad:** las matrices de PR no superan el presupuesto de jobs fijado.
- **CI05 Fusión:** nadie usa `gh pr merge --auto` ni `--admin` en scripts ni workflows; solo el controlador fusiona.
- **CI06 Artefacto:** el despliegue no reconstruye y comprueba el hash del artefacto.
- **CI07 Release:** el despliegue tiene `concurrency` sin cancelación y recupera primero lo pendiente.
- **CI08 Autoridad:** un job programado compara el ruleset efectivo (`gh api repos/{repo}/rules/branches/main`) con
  `config/ruleset-esperado.json` y avisa por ntfy si no coinciden.

Además:

- **Métrica diaria** (job programado con `schedule.timezone: Europe/Madrid`), que escribe un JSON en `.ci/metricas/`.
  - Mide: p50 y p90 de la puerta, espera en cola, % de minutos cancelados, tiempo de creación a fusión de las PR
    pequeñas y roturas de main.
  - Aviso en `config/pulso.json` si se pasa de los SLO dos días seguidos.
- **Política evaluada desde main:** el job de contratos de CI ejecuta los tests de `origin/main` contra los YAML de la
  PR, así un agente no puede cambiar a la vez la política y su test.
- Lección en `config/lecciones.json`: «fusionar solo a través de la autoridad de fusión».

## Fuentes

Consultadas el 15/12/2026; las de GPT, verificadas en la documentación oficial salvo lo marcado como pendiente.

GitHub:
- Merge queue (solo organizaciones o Enterprise):
  https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue
- Concurrencia y `queue: max`:
  https://docs.github.com/en/actions/writing-workflows/choosing-what-your-workflow-does/control-the-concurrency-of-workflows-and-jobs
- Checks saltados que cuentan como satisfechos:
  https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks
- Fusión por API con `sha` esperado: https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request
- Rulesets disponibles: https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets
- Saltar workflows deja los checks obligatorios pendientes:
  https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/skipping-workflow-runs

Mergify:
- Precios (plan Open Source): https://mergify.com/pricing
- Cola, compatibilidad con rulesets y CI de lotes: https://docs.mergify.com/merge-queue/
- **Pendiente:** compatibilidad completa con cuenta personal.

Cloudflare:
- Versiones y despliegues: https://developers.cloudflare.com/workers/configuration/versions-and-deployments/
- Rollbacks: https://developers.cloudflare.com/workers/configuration/versions-and-deployments/rollbacks/
- Límites: https://developers.cloudflare.com/workers/platform/limits/

Otras:
- Rondas de GPT High con búsqueda web: https://chatgpt.com/c/6b21944d-3338-83eb-a5e3-4a3d52abbd26 (crítica) y la ronda 1
  (`C:\tmp\gpt\r-ci-arq-1.txt`).
- `.ci/samuel52-medir-actions-2026-12-15.md` y los ADR 0003, 0004 y 0005.

## Decisión al aceptar (15/12)

1. **Controlador propio, no Mergify.** Mergify pide instalar una app de terceros con escritura en el repo y otra
   configuración que mantener; el repo ya tiene la pieza que hace falta (`scripts/cola_fusiones.py`: cola en serie,
   update-branch, `gh pr merge --match-head-commit`). El controlador de F1 sale de ahí, primero en sombra.
2. **F2: en borrador los checks obligatorios fallan, no se saltan.** Un check saltado cuenta como superado. Al hacer
   `gh pr ready`, entre el evento y el arranque de la CI nueva los checks del borrador (saltados = verdes) seguirían
   valiendo para el mismo commit y, con strict desactivado, el auto-merge podría fusionar sin CI. Por eso:
   - `ci-plan.yml` da `borrador=true` y `run=false` sin checkout ni plan;
   - el job que da cada contexto obligatorio tiene un primer paso que falla en borrador («PR en borrador: la CI
     pesada espera a `gh pr ready`»); en la puerta es el primer paso de `previa`;
   - `content-index-check` manda los tres grupos a `omitido`, que falla; `grupo` no corre.
   Control: `tests/test_ci_borradores.py`. Un rojo en un borrador no afecta a la autorreparación (solo mira main).
