# ADR 0010: herramienta de diagnóstico de fusión recalculada (17/12/2026)

rojo CI-027: git sin -z en fusion_recalculada.py; corregido con git_estado

## Corrección CI-027 (17/12/2026, PR #2429)
- Integrado `origin/main` sin conflictos en un worktree ligero propio.
- `tests_cambiados()` usa `git_estado.nombres()`; regresión con tildes y espacios en la ruta.
- Importación compatible con importlib mediante `sys.path.insert`, exigida por `test_git_estado_rutas`.
- El contrato CI-027 lista solo fuentes versionadas con `arbol_publicado.versionados()`: mantiene detector y
  aserción, sin materializar HTML/Pagefind. Detector comprobado sobre 352 fuentes: cero infracciones.
- Tras corregir la importación: fusión recalculada y contrato de importlib, **10 passed** en 59,22 s.
- Bloque final `pytest -q tests/test_git_rutas_nul.py tests/test_reparar_en_origen.py
  tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py`: **exit 0** tras el ajuste del listado.
- `git diff --check`: aprobado. No se repite la puerta completa: su único fallo de código quedó corregido y
  comprobado; los avisos restantes de generados y materialización los cubre Actions.
- Puerta previa: 33 contratos, 404 s. Detectó la importación anterior (corregida); dos avisos de generado local
  y un timeout de materialización de 300 s. Dependencia local reparada usando node_modules compartido.
- Main: último run completado no cancelado aprobado: https://github.com/davidpd89/web-escritor/actions/runs/50078172293.
- Rojo original: https://github.com/davidpd89/web-escritor/actions/runs/50018606895.
- Pendiente: CI remota y fusión a cargo del jefe; borrador y auto-merge sin modificar.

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
