# Contratos Python en rojo: #2379, #2369, #2350 (2026-12-16 noche)

Los tres rojos eran del head actual de cada PR (run `Required merge gate` del head_sha, sin run verde posterior). Ninguno superado ni cancelado.

| PR | Job rojo | Causa | Arreglo |
|---|---|---|---|
| #2379 | Contratos Python (3/3) | `tests/test_guia_selectores_vivos.py` importaba `html.parser.HTMLParser`; el trinquete `test_html_eventos.Trinquete` exige `from html_eventos import HTMLParser` | import cambiado en origen (este commit) |
| #2369 | Contratos Python (1/3) y (3/3) | `scripts/antes_de_push.py:71-72` (git sin `-z`, `ls-files` a pelo) y `tests/test_worktrees_ligero.py:32` (`ls-files` a pelo) | `antes_de_push.cambiados` usa `git_estado.nombres/entradas`; el test usa `arbol_publicado.versionados` |
| #2369 | SonarCloud (quality gate: new_security_rating 3 > 1) | NO es ruido: 2 vulnerabilidades nuevas: S6350 `qa/servidor_local.py:74` (pid leído de fichero a `taskkill`) y S8705 `scripts/worktrees.py:277` (argv reenviado en `autoactualizar`) | pid validado con `re.fullmatch` y se pasa el `group()`; argv filtrado con `ARG_REENVIO.fullmatch` (como `night-autorepair.id_ejecucion`). Si Sonar no reconoce el saneado, queda marcarlo en SonarCloud |
| #2350 | Contratos Python (2/3) | `merge-controller.yml` tiene `workflow_run` sin `branches: [main]` y `tests/test-workflow-run-solo-main.py` lo prohíbe | **NO arreglado**: ver decisión pendiente abajo |

Verificado en local (worktree ligero de la rama): test_guia_selectores_vivos, test_html_eventos, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas: 55 passed.
Pendiente: que CI confirme en verde tras el push (lo sigue el jefe).

## Decisión pendiente (#2350)
`branches: [main]` en el `workflow_run` del controlador lo dejaría sin efecto: el `workflow_run` de «Required merge gate» de una PR tiene `head_branch` = la rama de la PR. Opción razonada: excepción explícita en `tests/test-workflow-run-solo-main.py` solo para `merge-controller.yml` mientras no tenga `ref:`, `workflow_run.head_*` ni permisos de escritura (hoy cumple: lee el main de siempre, `contents/pull-requests: read`). El clasificador denegó mi edición de ese test de seguridad; la decisión es del jefe/usuario. Alternativa: quitar el disparador `workflow_run` y dejar solo `push: main`.
