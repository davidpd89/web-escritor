# Main-contratos rojo por claves internas en textos publicados (25/12/2026)

## Problema
- Run rojo: https://github.com/davidpd89/web-escritor/actions/runs/51820509196 (28bc2d4ec, 17:16 UTC).
- Falla `tests/test_limpiar_textos_marcado.py::test_main_publicado_esta_limpio`:
  `{'reading-texts:ficheros': 8, 'reading-texts:apartados': 8} != {}`.

## Causa
- #3095 (06602e1a9, 16:17) añadió `\w+_amazon|otros_papeles|medidas_y_peso|afines_ids` a `INTERNAL_LEFT` de
  `scripts/check-copy-tildes.py`, pero no limpió los textos ya publicados. 8 apartados de 8 fichas de
  `data/reading-texts/` citaban `saga_amazon`, `genero_amazon` u `otros_papeles` (escritos por #2955, #2975, #3086).
- El contrato solo corre en main (main-contratos), por eso la PR #3095 pasó.

## Arreglo (rama `fix/main-contratos-textos-marcado`)
- Limpiador oficial `limpiar_textos_marcado.limpiar_arbol(ROOT, aplicar=True)`: retira solo el apartado afectado
  (esta_edicion ×2, temas_y_enfoque, para_quien ×3, encaje_documentado ×2). La cola los reescribe. 75 líneas borradas, nada más.
- Fichas: isbn-9780996287661, 9782387817877, 9786289666175, 9788408324294, 9788408331681, 9788409901067,
  9788413148335, 9791388222030.

## Verificado en local
- `tests/test_limpiar_textos_marcado.py`: 5 passed.
- Tests previos al push (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 62 passed.
- Tras rebase sobre origin/main (6355e440a): `limpiar_arbol` en seco = `{}`.
- `puerta_previa.py`: superó 600 s, detenida; la cubre Actions.

## Pendiente
- Ver main-contratos verde en la rama (despachado a mano; URL en la salida del trabajador / PR).
- Arreglo permanente (fila en `.ci/pendientes/actions/2026-12-25-main-contratos-rojo-run-51820509196-3095.md`):
  que una PR que cambie `check-copy-tildes.py` ejecute `test_limpiar_textos_marcado.py` o limpie los datos en la misma PR.
