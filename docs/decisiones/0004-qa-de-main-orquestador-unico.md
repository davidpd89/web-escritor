# 0004 — QA de main en un orquestador único con matriz acotada

Estado: Aceptada (P0 ya en main; P1 pendiente)
Fecha: 2026-12-08

Sustituye la fase 1e de 0003 (4 carriles `qa-main-carril-N` con `queue: max`) y descarta la propuesta de 12
carriles de #1963 (cerrada sin fusionar: cambiaba un número sin medir ni consultar).

## Contexto

Datos de main de los últimos 490 runs (08/12):

- 12,6 workflows por push de media; hasta 45 cuando el cambio toca ficheros compartidos.
- Cola de QA en main con 4 carriles: de 10 a 68 min.
- 38 de 490 runs cancelados (7,8 %).
- Gate obligatorio de PR: 16 min de mediana. Funciona y no se toca.

`queue: max` guarda hasta 100 runs pendientes por grupo: no agrupa cambios, los apila. Cada uno de los 44
workflows repite checkout, restauración de la caché de generados y preparación de Playwright.

## Alternativas

1. **Workflows sueltos con carriles** (lo actual). Fragmenta el trabajo y acumula cola. Descartada.
2. **Orquestador único con matriz dinámica** (`max-parallel`, `fail-fast: false`). Lo usan home-assistant/core
   (`ci.yaml`: dorny/paths-filter + matriz) y vitessio/vitess (`cluster_endtoend.yml`: `max-parallel` dinámico).
   Elegida.
3. **QA de main solo por cron.** Retrasa la detección y GitHub puede retrasar o saltarse los cron con carga.
   Descartada como sustituto; se queda como complemento nocturno.
4. **No hacer nada / más carriles.** Más carriles quitan runners a las PR (cupo de 20 jobs). Descartada.

## Decisión

Un workflow `main-qa.yml` (push a main, dispatch y cron nocturno) con `concurrency: {group: main-qa,
cancel-in-progress: false}` y sin `queue: max`: una ejecución activa y una pendiente que el push siguiente
sustituye. Selecciona las suites por el diff desde el **último SHA validado con éxito**, no desde el commit
anterior, y las ejecuta en hasta 8 grupos equilibrados por duración, con `max-parallel: 4`.

## Motivo

La cola por defecto de GitHub ya hace lo necesario: termina lo activo, descarta lo intermedio y comprueba el estado
final. Comparar contra el último SHA validado evita perder cobertura: si se sustituye el push B (autores) y llega C
(libros), `git diff BASE..C` incluye los cambios de B. Preparar el árbol una vez y repartirlo quita repeticiones.

## Consecuencias

- **P0: despliegue y auditoría post-deploy. Ya está en main** (comprobado el 08/12):
  - `deploy-pages.yml` tiene `cancel-in-progress: false`, igual que la plantilla oficial
    `actions/starter-workflows/pages/static.yml`;
  - `postdeploy-deep-audit.yml` audita `workflow_run.head_sha` (`EXPECTED_RELEASE_SHA`) y avisa si producción
    sirve otro SHA.

  Pendiente de P0: tratar «producción sirve otro SHA» como SUPERSEDED (no cuenta como PASS) en vez de solo avisar.
- **P1: orquestador.**
  - Crear `main-qa.yml`.
  - Calcular la base:
    - candidatos: `actions/workflows/main-qa.yml/runs?branch=main&status=success`;
    - el primero que cumpla `git merge-base --is-ancestor`;
    - sin candidato, todas las suites; el cron nocturno también lanza todas.
  - Migrar los 44 workflows con la marca de 0003 y «Contratos en main».
  - Quitar sus disparadores `push` y los grupos `qa-main-carril-N`.
  - Mantener los disparadores `pull_request` de 0003 (su propio test).
  - El test `QaEnCarriles` se sustituye por uno que exija:
    - el grupo `main-qa`;
    - `max-parallel: 4`;
    - que no haya `push` a main en los workflows migrados.
  - **P1a, sombra (08/12).** `main-qa.yml` corre en cada push con un solo job de segundos y no lanza ninguna QA.
    `scripts/main_qa_seleccion.py` toma el inventario de los `on.push.paths` de los workflows en carril (la misma
    fuente que usa GitHub: no hay una lista aparte que se desincronice), aplica la semántica de filtros de GitHub
    (`*` no cruza `/`, `**` sí, decide el último patrón que casa) y compara, para el diff `before..sha`, su
    selección con los runs que GitHub creó para ese SHA. Paridad = ninguna QA lanzada por GitHub que la selección no
    lance. Aviso en el run si no hay paridad y JSON como artefacto (30 días). Contrato:
    `tests/test_main_qa_seleccion.py`.
  - **P1b, corte**, en otra PR y solo tras varios días de paridad con datos reales. Se decide entonces, con esos
    datos, cómo ejecuta las suites: matriz de grupos (esta ADR) o workflows reutilizables (`workflow_call`), que no
    admiten matriz (`uses` no acepta expresiones), tienen un límite de 50 llamadas por run y heredan
    `github.workflow`/`github.event_name` del llamador. Requisitos del corte (revisión GPT 08/12, contrastada con
    la documentación de GitHub):
    - **Base certificada, no run verde.** Un run de la sombra termina en verde sin haber ejecutado QA: la base del
      diff acumulado sale solo de runs con un job final `certificar` (todas las suites seleccionadas ejecutadas y en
      verde, ninguna omitida por un `if` interno) y su artefacto. Sin base certificada ancestra, todas las suites.
    - **Paridad con el mismo diff.** La sombra compara `before..sha` con lo que GitHub disparó; el diff acumulado
      (último certificado..sha) se valida aparte, porque es legítimo que seleccione más.
    - **Entrega del HTML por artefacto.** Un job `preparar` restaura la caché o genera; las suites dependen de él
      (`needs`) y bajan un artefacto por id. La caché queda para reutilizar entre runs, no como canal entre jobs, y
      desaparece el sondeo que hoy ocupa runners 14–23 min.
    - **Carriles en el llamador.** La concurrencia `qa-main-carril-N` va en los jobs de `main-qa.yml` (así cuenta
      igual para push, cron y dispatch); nunca el mismo grupo en llamador y llamado.
    - **Revisión completa garantizada.** `queue: single` puede reemplazar un cron pendiente por un push: el selector
      fuerza todas las suites si no hay certificado completo en 24 h. Un dispatch parcial nunca certifica.
    - Primero un piloto con 4 suites (Playwright, Lighthouse, una con dos jobs y una con diff) antes de las 44.
  - **P1b hecho por el camino corto (23/12/2026, decisión de David).** El despliegue se quedaba sin runner: Deploy
    Pages de 07:54 UTC seguía «queued» a las 08:35 detrás de pa11y ×4, reflow ×4, lighthouse, recommendations… del
    mismo push. Ninguna QA que prueba la web escucha ya `push`; `main-qa.yml` corre tras cada «Deploy Pages» en verde
    de main (`workflow_run`, rama main) y las lanza por `workflow_dispatch`. Inventario y `paths` en
    `config/qa-main.json` (la lista de GitHub ya no puede ser la fuente: `workflow_run` no admite `paths`). Base del
    diff por QA = SHA de su último run no cancelado (no hace falta certificado: cada QA deja su propio veredicto en
    main, que vigilan el autorreparador y el pulso); `cada_horas` limita las pesadas (reflow, pa11y, lighthouse 4 h;
    recommendations 3 h) y lo aplazado lo cubre el siguiente despliegue tras la ventana o el programado. Las que
    medían su diff con `github.event.before` reciben `inputs.base_sha`. Siguen en `push`: deploy-pages, generados,
    main-contratos, CodeQL, bypass y los checks offline (lint, ortografía, contratos de datos). Los carriles siguen
    en cada QA (`github.event_name == 'workflow_dispatch'`). Primero se despliega; después se prueba lo desplegado.
- **P2: medir y congelar.** 14 días o 150 fusiones sin tocar parámetros salvo fallo funcional:

  | Indicador | Objetivo |
  |---|---|
  | Gate PR, mediana | ≤ 17 min |
  | Gate PR, p95 | no sube más del 10 % |
  | Cola QA main, p95 | ≤ 10 min |
  | Cola QA main, máximo | ≤ 25 min |
  | Detección de regresión, p95 | ≤ 20 min |
  | Detección tras cambio transversal | ≤ 40 min |
  | Runner-minutos de QA por fusión | −30 % |
  | Despliegues activos cancelados | 0 |
  | Falsos rojos por SHA sustituido | 0 |
  | Suites perdidas | 0 |
  | Generaciones de QA a la vez | 1 |

  Medir con la API de runs y la de jobs (`gh api --paginate`). Los runner-minutos son la suma de las duraciones de
  los jobs, incluidos los cancelados que llegaron a empezar.

  Si se cumple, se congelan 60 días:
  - las 4 QA de main en paralelo;
  - los checks obligatorios;
  - no cancelar despliegues activos;
  - la selección desde el último SHA validado;
  - la caché de generados por commit;
  - el inventario de suites;
  - la auditoría nocturna completa.

  Solo se reabre ante incumplimientos sostenidos una semana, no por una fusión grande.

## Control automático

- Hoy: `tests/test_esperar_cache_main.py::QaEnCarriles` (4 carriles). P1 lo sustituye por el contrato del orquestador.
- Pendiente: medir los indicadores de P2 con un script que lea la API, sin un workflow nuevo.

## Fuentes

- GPT, High con búsqueda web, 08/12/2026: https://chatgpt.com/c/6b1800f3-e8a8-83ea-a2c4-312e335bae8d
- GitHub Docs: Concurrency, Matrix (`max-parallel`), `workflow_run`, Workflow runs API, Actions limits.
- actions/starter-workflows `pages/static.yml`.
- home-assistant/core `.github/workflows/ci.yaml`.
- vitessio/vitess `.github/workflows/cluster_endtoend.yml`.
