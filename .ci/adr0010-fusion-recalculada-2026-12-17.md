# ADR 0010: herramienta de diagnóstico de fusión recalculada (17/12/2026)

Tarea del jefe: ADR 0010 pasa a herramienta de diagnóstico, no a paso de la puerta.

## Cambios
- `scripts/fusion_recalculada.py <PR>`: fusiona la PR con el origin/main actual en un worktree temporal, corre los
  tests tocados por la PR (merge-base..cabeza) y por main (base congelada..main) y resume. Salida 0/1/2.
- `tests/test_fusion_recalculada.py`: caso #2396 en un repo git temporal (pasa congelada, falla con main actual), el
  caso inverso, el main que cumple, y conflicto sin worktrees huérfanos.
- ADR 0010: sección «Estado 17/12» con los 3 agujeros (carrera, tests no tocados, tope de 5 min).
- Lección `config/lecciones/test-de-repo-completo-con-base-vieja.json` (revision-manual: el control real es ADR 0008).
- `.github/workflows/` sin tocar.

## Verificaciones
- `pytest tests/test_fusion_recalculada.py`: 4 passed.
- Puerta local de lo tocado y los tres de ANTES DE CADA PUSH: ver resultado en el resumen de la PR.

## Pendiente
- Prueba real de `python scripts/fusion_recalculada.py <PR>` contra una PR abierta (el test solo usa repos temporales).
- Seguimiento de CI y fusión: el jefe.

## Sonar: Command Argument Injection (17/12, segunda vez hoy tras #2427)
- SonarCloud marcó 2 vulnerabilidades en `fusion_recalculada()` y `_resolver_pr()`. Arreglo sin NOSONAR: `numero_pr()` (entero
  positivo o error controlado), `ref_segura()` (regex estricta, no empieza por `-`) y `--` en git fetch/worktree/merge.
  Además `sys.stdout.reconfigure(encoding='utf-8', errors='replace')` para no perder acentos en cp1252.
- Tests nuevos: PR no numérica, `--main` que empieza por `-`, refs con guion inicial y salida con acentos.

| Clase de fallo | Medido | Arreglo permanente (pendiente) |
|---|---|---|
| scripts CLI que pasan argumentos sin validar a subprocess | #2427 (`pendientes_indice.py`) y #2429 (`fusion_recalculada.py`), 17/12 | helper común de validación + test que recorra `scripts/*.py` con subprocess |
