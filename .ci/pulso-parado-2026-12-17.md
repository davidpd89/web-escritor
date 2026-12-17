# Pulso parado desde 11/12 (17/12/2026)

## Causa (medida)
`scripts/pulso.py` (#1757, `config/pulso.json`) solo se lanzaba desde `scripts/night-autorepair.cmd` (línea del pulso, cada hora). Ese lanzador es el de la tarea de Windows `web-escritor-autorepair`, Disabled desde el 11/12 (#2418). Sin tarea, no hay pulso ni aviso ntfy. Solo es deteccion (gh + ntfy), sin LLM.

## Cambios
- `empleados-latido.yml` (workflow de mantenimiento ya existente y programado): cron `17 * * * *` y job `pulso` que corre `python scripts/pulso.py --actions`. El job `latido` conserva su cron diario y se salta en el horario. No se crea workflow nuevo, así no entra en el registro de empleados. ADR 0009 (#2366): no hay fichero del ADR en main; se evita workflow nuevo por prudencia y no se toca el gate de PR.
- `--actions`: filtra a comprobaciones que solo ven GitHub (workflow, main_rojo, racha_main, pr_atascada) y no falla el job. Estado entre ejecuciones en `actions/cache` para no repetir avisos (recordatorio cada 24 h).
- Nuevas detecciones: `racha_main` (>=3 fallos seguidos por workflow, push/schedule) y `pr_atascada` (auto-merge activo >60 min en DIRTY/BLOCKED, medido desde `autoMergeRequest.enabledAt`).
- Tests: `tests/test_pulso.py` (RachaMain, PrAtascadas, PulsoProgramado: falla si ningún workflow con cron horario corre el pulso, si usa LLM o si el modo actions incluye la tarea autorepair).
- `.ci/PENDIENTES.md`: fila en ACTIONS.

## Verificación
Local: test_pulso, test_empleados_registro, test_workflow_policy, test_workflow_secret_boundaries, test_workflow_claves_unicas y los tres de ANTES DE CADA PUSH en verde. En real: NO verificado (hasta fusionar no hay schedule).

## Pendiente
- Crear el secreto de repo `PULSO_NTFY_TOPIC` (David); sin él el aviso queda solo en el resumen del job.
- Verificar tras fusionar un run `schedule` de `empleados-latido.yml` con el job `pulso`.
- `web-escritor-autorepair` sigue Disabled (no se toca; decisión del jefe). El pulso local de Windows también corre si se reactiva: avisos duplicados posibles.
