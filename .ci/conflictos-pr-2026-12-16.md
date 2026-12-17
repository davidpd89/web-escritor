# Conflictos de PR (DIRTY) — 16/12/2026

Tarea: fusionar origin/main en 9 PR en conflicto. Worktrees ligeros en C:/GIT/we-conf/pNNNN (desechables).

## Resueltas (merge de origin/main + puerta local + push)
| PR | Conflicto | Resolución |
|---|---|---|
| #2393 | .ci/PENDIENTES.md | línea de samuel68 de main (NO REPRODUCIBLE) + línea OBSOLETA conciliada de la rama |
| #2391 | .ci/PENDIENTES.md | línea «Medir otra vez la CI» con resultado de main + línea de CI descongelada de la rama |
| #2379 | .ci/PENDIENTES.md, config/lecciones.json | PENDIENTES: samuel67 [x] de la rama + samuel68 de main. `config/lecciones.json` ya no existe en main (#2394, un fichero por lección): lección `guia-selector-sin-elemento` movida a `config/lecciones/` |
| #2370 | .ci/PENDIENTES.md | conservadas ambas partes |
| #2369 | config/lecciones.json | 3 lecciones de la rama pasadas a `config/lecciones/*.json` |
| #2359 | config/lecciones.json | 1 lección (`catalogo-movil-tactil-hover-teclado-carga`) pasada a fichero propio |
| #2340 | config/lecciones.json | 1 lección (`listas-de-genero-coherentes`) pasada a fichero propio |

Puerta local: tests/test_reparar_en_origen.py, test_check_reading_data_cobertura.py, test_gh_listas.py (hook pre-push, 41 passed en #2393/#2391) y tests/test_lecciones*.py (7 passed) en las de lecciones.

## NO resueltas (conflicto en código, no obvio) — NO tocadas
- **#2356**: `mapa-del-sitio/index.html` (HTML generado; habría que regenerar con el generador, no fusionar a mano).
- **#2351**: `assets/v1-shell.js`, `lectores-beta/enviar-manuscrito/index.html`, `scripts/asset-version-hashes.json` (código + huellas de assets; tras fusionar, rebump de versión/hashes).

## Pendiente
- CI de las PR empujadas la sigue el jefe; no se ha comprobado verde.
- #2345, #2331 y PR automation/* sin tocar, como se pidió.
