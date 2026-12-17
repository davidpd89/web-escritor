# Pendientes por fichero (17/12/2026)

## Problema medido
`.ci/PENDIENTES.md` era un fichero único (143 líneas) que casi toda PR editaba. 10 PR abiertas lo tocaban
(#2425 #2423 #2422 #2416 #2401 #2383 #2381 #2375 #2370 #2368); cada fusión dejaba DIRTY a las demás (#2401 volvió a
DIRTY minutos después de resolverla). `merge=union` no sirve: GitHub no ejecuta drivers de .gitattributes.

## Cambios (una PR)
- `scripts/pendientes_indice.py`: lee `.ci/pendientes/<seccion>/<AAAA-MM-DD>-<slug>.md` (frontmatter: estado `[ ]`/`[x]`/`nota`,
  prioridad, tarea, pr) y genera `.ci/PENDIENTES.md`. Opciones: sin argumentos (regenera), `--comprobar`,
  `--nuevo <seccion> --tarea ... [--pr N]` (crea la fila), `--migrar [--origen REF:ruta] [--forzar]`.
- Migración hecha con `--migrar` desde origin/main: 100 filas en 11 secciones. El propio comando comprueba la ida y vuelta
  (el índice regenerado tiene las mismas 112 líneas no vacías que el origen) y aborta si no coincide; sin edición a mano.
- `.ci/PENDIENTES.md` ya no se versiona (`git rm --cached`; sigue ignorado). `.gitignore`: `.ci/` pasa a `.ci/*` +
  `!.ci/pendientes/`, así las filas nuevas entran sin `git add -f` (los informes `.ci/*.md` siguen con `-f`).
- Sección nueva `actions` («ACTIONS: registro problema → solución permanente») con la fila de este problema, `[ ]`.
- `scripts/agente/inicio.py` lee las filas abiertas de los ficheros (antes leía el PENDIENTES.md local, que en un
  worktree nuevo no existía).
- Skill `causa-raiz` y norma (`C:\Users\pblac\ia\norma-corta.md`): «fichero nuevo en `.ci/pendientes/actions/`».
- Contrato `tests/test_pendientes_por_fichero.py`: PENDIENTES.md no está versionado (ninguna PR lo edita a mano),
  frontmatter y nombres válidos en todas las entradas y secciones, índice determinista con cada entrada una vez,
  migración sin pérdida, rechazo de entradas mal formadas.

## Comprobado
- `pytest` de lo tocado + los tres de ANTES DE CADA PUSH (test_reparar_en_origen, test_check_reading_data_cobertura,
  test_gh_listas) + test_clean_main_tree + test_git_estado_rutas + test_agente_guarda: todo en verde.
- `tests/test_arbol_publicado.py::test_los_mjs_tampoco` falla solo en mi worktree (checkout parcial sin `assets/`):
  entorno, no la PR.
- `python scripts/agente/inicio.py` lista las filas abiertas desde los ficheros.

## Pendiente
- CI de la PR: no comprobado (lo lleva el jefe). La fila de `actions` queda `[ ]` hasta verlo en real: dos PR
  concurrentes con filas nuevas se fusionan sin DIRTY.
- Si otra PR toca PENDIENTES.md y se fusiona antes que esta, aparecerá conflicto modify/delete: `python
  scripts/pendientes_indice.py --migrar --forzar` rehace los ficheros desde origin/main (determinista).
- **PR abiertas que tocan `.ci/PENDIENTES.md`** (sus filas hay que pasarlas a ficheros tras fusionar esta; no lo
  hice yo, algunas son PR de datos del bot): #2425 #2423 #2422 #2416 #2401 #2383 #2381 #2375 #2370 #2368.
  Método por PR: quitar su cambio en PENDIENTES.md (`git checkout origin/main -- .ci/PENDIENTES.md` no vale: se borra
  con `git rm --cached`) y crear sus filas con `--nuevo <seccion> --tarea ...`. #2401 además añadía la sección ACTIONS
  y `merge=union` en .gitattributes (ya innecesario).

## Hallazgo: SonarCloud tumba la PR (17/12)
- **Clase**: scripts CLI nuevos sin validar rutas/args. SonarCloud marcó 2 vulnerabilidades en `leer_origen()` de
  `scripts/pendientes_indice.py` (Path Traversal y Command Argument Injection vía argumentos CLI;
  `new_security_rating` 3, umbral 1). Aparece al final de la cola de CI, tarde y con la PR ya lista.
- **Arreglo en esta PR (de raíz, sin NOSONAR)**: la ruta se resuelve con `Path.resolve()` y debe quedar dentro de la
  raíz del repo (si no, `SystemExit` claro); el ref para git se valida con `RE_REF_SEGURA`, se rechaza lo que empieza
  por `-` y se pasa tras `--end-of-options`. Tests nuevos en `tests/test_pendientes_por_fichero.py`.
- **Arreglo permanente propuesto**: helper común en `scripts/` (p. ej. `scripts/_validar.py` con `ruta_en_repo()` y
  `ref_git_seguro()`) y un test que exija que todo script CLI con `argparse` que abra rutas o llame a `git` pase por él.
  Sin fila `[x]` hasta verlo en main.

## Prompt para continuar
«Revisa las PR #2425 #2423 #2422 #2416 #2401 #2383 #2381 #2375 #2370 #2368 tras fusionarse la PR de pendientes por
fichero: pasa sus cambios de .ci/PENDIENTES.md a ficheros en .ci/pendientes/ con scripts/pendientes_indice.py --nuevo.
Informe: .ci/pendientes-por-fichero-2026-12-17.md»

## 17/12 tarde (h7b)
DIRTY por #2416/#2423 resuelto; rojo por git ls-files a pelo. Fusionado origin/main (0b9e3cf82b1): las filas nuevas de `.ci/PENDIENTES.md` (#2416, #2423, #2428, #2368, #2381; 10 actualizadas, 29 nuevas) pasan a `.ci/pendientes/`; `test_pendientes_md_no_se_versiona` usa `arbol_publicado.versionados`. Comprobado: pytest de arbol_publicado, pendientes_por_fichero y los tres de antes de cada push (75 ok; falla `test_los_mjs_tampoco` solo en el worktree ligero, falta assets/404-redirect.js). `puerta_previa.py` supera 10 min: la cubre Actions.
