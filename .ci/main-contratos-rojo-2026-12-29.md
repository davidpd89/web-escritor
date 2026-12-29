# main-contratos rojo 29/12 — arreglo en origen

Fecha: 2026-12-29 (continuación tras atasco de la sesión anterior, pid 25396).
Rama: `arreglo/main-contratos-29-12` (worktree `.worktrees/contratos-29`).

## Causa (run rojo 52422555237, a11f85e91)
https://github.com/davidpd89/web-escritor/actions/runs/52422555237

1. `tests/test_materializar_generados.py::test_fuentes_son_el_cierre_de_imports_de_los_builders`:
   #3390 (1890b1c2b) hizo que un builder importe `scripts/precarga_letras.py`, que no estaba en
   `FUENTES` de `scripts/materializar_generados.py`.
2. `tests/test_textos_pantalla_registrados.py::test_textos_con_pagina_registrada_son_publicables`:
   #3394 (a11f85e91, tildes detectadas campo a campo) pasó a descartar tres textos de pantalla con
   página publicada: q130283, q41542, q56302682 (palabras sin tilde: homónima, cinematográficas,
   más, Japón, dirección, Compitió...).
3. El fallo de metodologia-editorial del mismo run ya lo arregló #3399 (575bbaad3).

## Cambios
- `scripts/materializar_generados.py`: `scripts/precarga_letras.py` en `FUENTES`.
- `data/reading-screen-texts/{q130283,q41542,q56302682}.json`: tildes puestas (solo ortografía).
- Fila en `.ci/pendientes/actions/2026-12-29-main-contratos-rojo-29-12-run-5242255523.md`.

## Verificado en local
- `pytest tests/test_textos_pantalla_registrados.py` + las 4 de «antes de cada push»: 63 passed.
- `python -m unittest tests.test_materializar_generados`: 29 OK.
- `python scripts/puerta_previa.py` (14 contratos): todo en verde. Ojo: deja regenerados los HTML de
  `atlas-literario/`; se descartaron, no van en la PR.

## Pendiente
- PR, auto-merge y run de main-contratos.yml en la rama: URLs en la salida de la sesión.
- Permanente: la puerta de las PR #3390/#3394 no eligió estos dos contratos (ver fila de pendientes).
