# Contratos del catálogo en rojo (29/12) — libros en borrador con precio

Fecha: 2026-12-29 (continuación tras atasco, sesión anterior pid 23364).
Worktree: `.worktrees/contratos-borrador`, rama `ci/contratos-catalogo-verde-2026-12-29`.

## Causa
- Runs rojos en main: 52585041120 (36aa40d4d) y 52594616242 (1ada311f7).
  `test_prices_belong_to_published_books`: 4 ofertas de libros en estado `borrador`.
- Origen: la carga del 29/12 (#3403). `repair_reunir_ediciones` deja tres libros en borrador sin precio;
  el barrido de main les actualiza el precio, y `unir_libros` (scripts/rebase-regenerando.py) une campo a campo:
  `estado` de la carga y `formatos_compra` de main → borrador con precio.

## Arreglo en origen (ya en main)
- PR #3450 https://github.com/davidpd89/web-escritor/pull/3450 (fusionada 20:30 UTC):
  `unir_libros` aplica `sin_precio_en_borrador` (la misma regla que al retirar) + test nuevo en
  `tests/test_rebase_regenerando.py`; quita el precio de isbn-9791388472152, isbn-9791399090185 e
  isbn-9798256260132 (sin página publicada).

## Verificado
- Workflow despachado en la rama sobre da0e00be9 (= main con #3450): run 52610528481 **success**
  https://github.com/davidpd89/web-escritor/actions/runs/52610528481

## Pendiente
- Ver verde en un run de main: el dispatch 52607803429 y el push 52604633141 se cancelaron (concurrencia).
- Fila: `.ci/pendientes/actions/2026-12-29-contratos-del-catalogo-rojo-29-12-runs-5.md`.
