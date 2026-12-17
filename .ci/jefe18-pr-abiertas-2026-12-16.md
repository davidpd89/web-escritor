# jefe18: PR abiertas (16/12/2026)

| PR | Causa | Acción | Estado |
|---|---|---|---|
| #2346 | `miles_es.py` fuera de FUENTES; conflicto herramientas/* | Añadido a FUENTES; merge main | Empujado, CI pendiente |
| #2348 | test listaba con `git ls-files` a pelo | `arbol_publicado.versionados` | Empujado, CI pendiente (shard 1/3: tiempo/descanso, sin tocar) |
| #2349 | Sonar S8707 (ruta de argv) | Ruta acotada a la carpeta de artefactos | Empujado, CI pendiente |
| #2352 | Sonar S6105: redirección abierta real | Destino siempre con origen; test nuevo | Empujado, CI pendiente |
| #2356 | Sonar S2871 sort sin comparador | `localeCompare` | Empujado, CI pendiente |
| #2357, #2351, #2354, #2347, #2340 | Conflictos con main | Merge main (hashes, lecciones.json, v1-shell v51) | Empujado, CI pendiente |
| #2359 | Conflicto + sin auto-merge; byline 23,19 px (<24) | Merge, `padding-block:5px`, auto-merge activado | Empujado, CI pendiente |
| #2343 | Fallo real target-size (`/recomendaciones/pagina/26/`), no cancelación; el CSS está en main | Lo corrige #2359; relanzar tras fusionarlo | Pendiente |
| #2350 | `test-workflow-run-solo-main.py` exige `branches: [main]`; el controlador no lo lleva | Excepción denegada por el clasificador; sin cambios | Pendiente de decisión de David |
| #2362, #2353, #2347, #2340, #2345, #2331 | — | No se tocan | — |

## Arreglo estructural (no hecho)
Ni jefe15 (ADR 0009) ni merge_controller.py relanzan jobs cancelados. Falta `scripts/relanzar_cancelados.py`
(cancelled, run_attempt 1, mismo head sha, PR no borrador, una vez) con `gh run rerun --failed`, su test y un workflow.
`tests/test_ci_arquitectura.py` solo existe en la rama de jefe15. El worktree propio no terminó el checkout
(máquina saturada; `.worktrees/jefe18` quedó parcial y sin registrar: borrar).

## Notas
- No existe `.claude/skills/causa-raiz/SKILL.md`.
- Pre-push local pasado en cada PR. Nada de lo empujado está aprobado por CI aún.
