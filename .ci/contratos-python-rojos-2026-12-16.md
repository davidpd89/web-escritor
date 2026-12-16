# Contratos Python en rojo: #2379, #2369, #2350 (2026-12-16 noche)

Los tres rojos eran del head actual de cada PR (run `Required merge gate` del head_sha, sin run verde posterior). Ninguno superado ni cancelado.

| PR | Job rojo | Causa | Arreglo |
|---|---|---|---|
| #2379 | Contratos Python (3/3) | `tests/test_guia_selectores_vivos.py` importaba `html.parser.HTMLParser`; el trinquete `test_html_eventos.Trinquete` exige `from html_eventos import HTMLParser` | import cambiado en origen (este commit) |
| #2369 | Contratos Python (1/3) y (3/3) | `scripts/antes_de_push.py:71-72` y `tests/test_worktrees_ligero.py:32` listan rutas con git sin `-z` / `git ls-files` a pelo | ver su commit |
| #2350 | Contratos Python (2/3) | `merge-controller.yml` con `workflow_run` sin `branches: [main]` | ver su commit |
| #2369 | SonarCloud | ver su commit / nota en la PR | |

Verificado en local (worktree ligero de la rama): test_guia_selectores_vivos, test_html_eventos, test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas: 55 passed.
Pendiente: que CI confirme en verde tras el push (lo sigue el jefe).
