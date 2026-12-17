# Disco C: medida, limpieza segura y node_modules compartido (16/12/2026, tarea b9)

## Disco libre
- Antes (19:05): **4,8 GB**. Después (19:32): **4,5 GB**. Se liberó poco (≈0,15 GB) y otros trabajadores siguieron
  escribiendo mientras tanto; mi instalación compartida de node_modules ocupa 0,24 GB (una vez para todos).

## Los 15 mayores (medidos con script, 19:06–19:11)
| GB | Qué |
|---|---|
| 18,84 | `C:/GIT/web-escritor/.git` (objetos de todos los worktrees) |
| 6,33 | `C:/GIT/web-escritor-social-runner` (completo + node_modules 0,24) |
| 5,06 | `C:/tmp` (no se toca) |
| 3,20 | `%LOCALAPPDATA%/ms-playwright` (3 versiones de chromium/headless, 2 de firefox y de webkit) |
| 2,32 | `.worktrees/gemini-verificacion-1213` (bloqueado, con cambios) |
| 2,19 | `.worktrees/codex-encargo20-datos` (sin PR, 507 ficheros propios) |
| 2,08 | `.worktrees/samuel75` (con cambios) |
| 2,08 | `C:/GIT/wt-jefe19-hash` (PR #2387 abierta) |
| 2,07 | `.worktrees/jefe08` (PR #2369 abierta, con cambios) |
| 1,91 | `.worktrees/router-seguro-1212` (con cambios) |
| 1,81 | `.worktrees/gemini-cierre-1213` (bloqueado) |
| 1,74 | `.worktrees/ia-formatos` (sin PR, propio) |
| 1,71 | `C:/GIT/wt-autorepair-47617014268` (con cambios) |
| 1,68 | `C:/GIT/wt-repro-2087` (sin rama, con cambios) |
| 1,52 | `~/.cache/puppeteer` |

Totales: worktrees ≈ 55 GB en 110 (34 completos, no parciales). node_modules **reales** (no uniones): 12 × 0,24 =
2,9 GB. `.venv` en worktrees: 0. `%TEMP%` 1,47 GB. npm-cache 0,42 GB. Caché de pip: vacía (2 kB).
Nota: Python 3.11 cuenta el contenido a través de las uniones; 8 worktrees enlazados salen con 0,24 GB de más.

## Limpieza hecha (criterio de la tarea)
- `git worktree remove` (sin --force) de **samuel61**: el único limpio, con la rama en main, sin tocar en 3 h,
  sin bloqueo y fuera de en-curso. El resto no cumplía: con cambios, bloqueados, PR abierta, tocados hace <3 h, o
  ramas sin PR cuyo contenido **no** está en main (comprobado fichero a fichero contra origin/main: 23 «propios»).
- `npm cache clean --force`: 0,42 → 0,35 GB (lo que queda es `_npx`, que no limpia). `pip cache purge`: no hacía falta.
- No se tocó: C:/tmp, we-fa, we-rep2, samuel70, we-s70-foco, we-wt-ci-rapido (en-curso), ningún worktree con cambios.

## Causa estructural y arreglo (PR)
- El checkout principal `C:/GIT/web-escritor` va **609 commits por detrás** de origin/main y tiene cambios sin
  commit: su `package-lock.json` nunca coincide con el de los worktrees, así que `local-ci.node_modules_listos`
  hacía `npm ci` en cada worktree (0,24 GB y ~1–2 min por copia).
- Arreglo: `scripts/worktrees.py node_modules()` instala **una vez por huella** de package.json + lock en
  `<principal>/.local/node-modules/<huella>/` (npm ci en temporal + renombrado atómico) y enlaza con unión;
  `nuevo` enlaza si ya existe; `local-ci` lo usa en vez de `npm ci`; `limpiar` quita las instalaciones que nadie
  enlaza y llevan 3 días sin tocar; orden nueva `python scripts/worktrees.py node <nombre|ruta>`.
- Comprobado a mano: `git worktree remove` (con y sin --force) y `shutil.rmtree` quitan la unión sin tocar el
  destino. Prueba real: `node` en mi worktree instaló el almacén `4288b78aeff1` en 1 min y `require('playwright')` funciona.
- Tests: `tests/test_worktrees_node_modules.py` (5), más test_local_ci_shards y test_limpieza_disco: 57 ok; puerta
  previa al push (reparar_en_origen, cobertura, gh_listas): 41 ok.

## Pendiente / propuestas (no hechas: fuera de lo autorizado)
- Actualizar el checkout principal a origin/main (tiene cambios sin commit del usuario: decidirlo David/jefe).
- ms-playwright: chromium/headless 1217 y 1228, firefox-1511 y webkit-2272 son versiones viejas (~1,6 GB).
- puppeteer 1,5 GB y `web-escritor-social-runner` 6,3 GB (completo): revisar si siguen haciendo falta.
- Norma: añadir «no hagas `npm ci` en un worktree; usa `python scripts/worktrees.py node <nombre>`».
- #2374 (disco-c/arreglo) toca otras partes de worktrees.py (worktrees sin PR); no se solapan.
