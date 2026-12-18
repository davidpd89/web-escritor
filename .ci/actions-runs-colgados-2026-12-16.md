# Runs de Actions «colgados» — 16/12/2026 (consulta 18:35-18:51 UTC, solo lectura)

Tarea del jefe (16/12, 19:30 hora de Madrid). No he cancelado ni relanzado nada y no he tocado ningún workflow.

## Conclusión

- **Ninguno de los runs largos está colgado de verdad, salvo el run fantasma de noviembre.** Ninguno espera un
  environment: hay 0 runs en estado `waiting` y ningún job con aprobación pendiente.
- Todos esperan **runner**, y la espera se paga **una vez por cada nivel de jobs en serie**:
  `plan` → trabajo (matriz) → job resumen. Cada nivel vuelve a la cola de runners.
  - Espera de runner desde las 16:00: mediana **32 min**, p90 **59 min**, máximo 106 min (287 jobs).
  - Un run de 3-4 niveles se pasa 1,5-2 h en cola aunque sus jobs duren minutos.
- Concurrencia real medida cada 20 min: entre 1 y 10 jobs a la vez, nunca 20. El límite no es el número de runners en
  paralelo. Es el **número de jobs que hay que asignar**: a las 17 h arrancaron 162 jobs y **122 duraron menos de
  90 s**. Desde las 16:00, los jobs cortos más frecuentes son `plan / plan` (67), `Marcadores de salto de CI` (25),
  el resumen `content-indexes` (20) y `Required merge gate` (16).
- GitHub Status: Actions «operational». No es una incidencia de GitHub.

## Runs en curso de más de 1 h (estado a las 18:35; a las 18:51 entre paréntesis)

| Run | Workflow / rama | Creado (UTC) | Edad a las 18:35 | Qué espera |
|---|---|---|---|---|
| 43671627810 | Required merge gate / fix/qa-ingesta-timeout | 15/11 03:16 | 31 días | **Fantasma**: su único job acabó en success el 15/11 a las 03:21 y el run sigue `in_progress`. No ocupa runner. Solo se puede quitar con force-cancel |
| 49822954911 | Sitewide Reflow QA / main (push) | 14:42 | 3 h 53 min | Runner, por niveles: plan esperó 57 min, rotation 101 min y los shards ~50 min. (18:51: el resumen `reflow-sitewide` sigue en cola de runner desde las 18:38) |
| 49832628725 | Refresh radar clock outputs / main (schedule) | 15:26 | 3 h 09 min | Concurrencia `refresh-radar-clock` hasta las 16:21 y runner hasta las 17:25. Desde entonces **ocupa 1 runner esperando** a la CI que lanzó a las 17:45 en `automation/radar-clock-…-49832628725` (8 runs, 6 de ellos en cola a las 18:35). `timeout-minutes: 110`: corta hacia las 19:15 si esa CI no acaba |
| 49851978318 | Check content indexes / fix/social-refresh-sin-catalogo | 16:53 | 1 h 42 min | Runner: plan esperó 13 min y la matriz 26-34 min. (18:51: queda el resumen en cola) |
| 49857140887 | Lighthouse CI / feat/lecciones-por-fichero | 17:17 | 1 h 18 min | Runner (plan 14 min, lighthouse 58 min). (18:51: acabó en success) |
| 49857232758 | Check content indexes / jefe16/bugs-web-auto | 17:17 | 1 h 18 min | Runner (matriz 43-56 min). (18:51: queda el resumen en cola) |
| 49858181002 | Check content indexes / jefe15/ci-puerta-rapida | 17:22 | 1 h 13 min | Runner: plan 19 min, matriz 45 min y, desde las 18:36, el resumen en cola |
| 49858181071 | Lighthouse CI / jefe15/ci-puerta-rapida | 17:22 | 1 h 13 min | Runner (plan 29 min, lighthouse 42 min). (18:51: acabó en success) |
| 49859776082 | Check content indexes / orden-claves-categorias/arreglo | 17:29 | 1 h 06 min | Runner: plan creado a las 17:29, no arrancó hasta las 18:34; luego la matriz, en cola desde las 18:35 |

Los dos Sitewide Reflow de las 14:27 y las 14:42 que citaba el jefe: el de las 14:42 es 49822954911. El de las 14:27
(49819806171, schedule) **nunca arrancó**: está `queued`.

Los jobs `content-indexes (catalogo)` que estaban en curso duraban lo normal: 8-16 min en los runs correctos recientes.

## Los 115 runs en cola (más 24 `pending` por concurrencia)

Clasificación a las 18:35. Para «superado» se compara el sha del run con el head de las 35 PR abiertas; las ramas
fusionadas o cerradas salen de las últimas 300 PR.

| Tipo | Runs |
|---|---|
| PR abierta, sha actual (legítimos) | 93 |
| PR abierta con head distinto del sha del run (superado) | **1**: 49857123967 Check content indexes, docs/pendientes-conciliados-2026-12-16 |
| Rama de PR cerrada sin fusionar | **1**: 49826061038 Sitewide Reflow QA, automation/radar-clock-2026-12-16-49801281840 |
| Rama fusionada | 0 |
| main | 20, de los que **6** están superados por un push posterior del mismo workflow (ver abajo) |

Los 24 `pending` (21 de main y 3 de PR) esperan su grupo de concurrencia. GitHub solo deja uno pendiente por grupo,
así que ahí no hay nada que cancelar.

Runs de main superados (`group: …-${{ github.run_id }}` en push, así que en main nunca se agrupan):

- Sitewide Reflow QA (push): 49818819055 (53056ca7, 14:23), 49819550049 (d4a3d8b6, 14:26),
  49833046808 (51eb1531, 15:28) y 49836985351 (26bf3b4e, 15:45). Los cubre 49852133123 (d64c434b, 16:54).
- Pa11y (push): 49833046800 (15:28) y 49836985334 (15:45). Los cubre 49852133193 (16:54).
- Opcional: 49819806171 Sitewide Reflow QA de las 14:27 es el cron de las 03:17 con 11 h de retraso, sobre el mismo sha
  que el push de las 14:26. Lo dejo fuera de la cifra porque el cron es la auditoría completa.

### Número exacto de runs cancelables: **9** (10 con el schedule opcional)

1 PR superada + 1 rama cerrada + 6 de main superados + 1 fantasma (43671627810, con
`POST /actions/runs/{id}/force-cancel`).

Para hacerlo con permiso de David: `gh run cancel <id>` para los 8 primeros y `gh api -X POST
repos/davidpd89/web-escritor/actions/runs/43671627810/force-cancel` para el fantasma.

**Efecto real: poco.** Libera unos 8 runs de los 115 (~30 jobs). El resto de la cola es legítimo: 33 PR listas × la
batería obligatoria. Cancelar no desatasca. Lo que desatasca es reducir los jobs por PR y los niveles en serie.

## Causas estructurales y propuestas (con cifra)

1. **Jobs por PR y niveles en serie.** 93 runs de PR legítimos. Cada workflow pesado tiene 3-4 niveles
   (`plan` → trabajo → resumen) y cada nivel espera ~32 min de mediana a un runner.
   - Lo ataca ya la PR #2366 (ADR 0009, jefe15, abierta y BLOCKED): saca Pa11y, Lighthouse y reflow de la PR (en la
     cola hay 26 + 21 + 7 = 54 runs de esos tres) y hace que en main se agrupen.
   - **Propuesta (sin PR mía, para no duplicar #2366):** fusionar #2366 antes que el resto. Y, en una fase siguiente,
     quitar los niveles `plan` y resumen como jobs aparte (calcular el plan en un paso del primer job, o una sola vez
     en la puerta). Eso ahorra ~1 asignación de runner por nivel: unos 67 jobs `plan` en 2 h 40 min y ~30-60 min de
     cola por run.
2. **main no se agrupa en los workflows obligatorios pesados**, porque usan `github.run_id` como grupo en push: hay 6
   runs superados en cola ahora mismo. #2366 lo cambia para reflow, Pa11y y Lighthouse (grupo `…-main`, un activo y
   uno pendiente). No hace falta otra PR.
3. **El radar clock retiene un runner mientras espera.** `scripts/publish-radar-refresh.py` lanza 8 workflows y
   sondea sus resultados dentro del mismo job, hasta 110 min. Hoy ha habido 2 ejecuciones (49801281840 y
   49832628725), y la actual ocupa 1 runner desde las 17:25, compitiendo con la CI que él mismo espera.
   - **Propuesta:** partirlo en «lanzar y salir» y una fase de cierre disparada por `workflow_run`, o por el
     schedule de respaldo, que fusione cuando todo esté en verde.
   - No lo he preparado: es un workflow fuera del alcance del ADR 0009, que trata de los checks obligatorios de PR.
4. **Run fantasma**: 43671627810 lleva 31 días `in_progress`. No ocupa runner, pero ensucia los recuentos. Solo
   force-cancel.

## Verificaciones hechas

- `gh api …/actions/runs?status={in_progress,queued,waiting,pending}` (11 / 115 / 0 / 24 a las 18:35).
- Jobs de los 9 runs de más de 1 h y estado de nuevo a las 18:51.
- Línea temporal de concurrencia y espera de runner con los jobs de los 307 runs creados desde las 13:00.
- Diff de #2366 en lo que toca a `concurrency`.

## Pendiente

- Permiso de David para cancelar los 9 (o 10).
- Fusionar #2366.
- Decidir si se parte el radar clock (propuesta 3).
- No he abierto ninguna PR. El informe queda en el índice con `git add -f`, sin commit: main local tiene cambios
  preparados de otros que no son míos.
