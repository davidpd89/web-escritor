# PR #2728 (árbol de géneros D6): contrato render_hub en rojo — 23/12/2026

## Fallo
- Run 51269798229: «Contratos Python (1/3)» y «Humo del catálogo» fallan en el mismo sitio:
  `tests/test-reading-catalogue.py:61` `assert m.render_hub(original, ...) == recomendaciones/index.html`.
  El Humo llama a ese mismo test con `--browser-fixture`, así que es un único fallo.

## Causa
- La PR añade el estado global `ROUTE_AGES` (Infantil y juvenil agrupa por tramo de edad) y `render_outputs` lo fija
  con `set_route_ages(data['libros'])` antes de pintar. El test llama a `render_hub` directamente sin fijarlo, así que
  las rutas de los 63 libros con `edad_recomendada` caen en la banda del departamento y el HTML no coincide con el
  generado por el builder. No hacía falta regenerar nada: `recomendaciones/` se materializa en CI.

## Arreglo
- `tests/test-reading-catalogue.py`: `m.set_route_ages(original['libros'])` justo después de `m.load_texts(ROOT)`,
  igual que hace `render_outputs`.

## Comprobado
- pytest de la puerta rápida + `tests/test_generos_jerarquia.py`: 65 passed.
- `py_compile` del test.

## Pendiente
- No corrí el test completo en local (necesita materializar el catálogo, ~1,5 GB de RAM). Lo cubre Actions.
- `puerta_previa.py` lista 128 contratos (más de 50): los cubre Actions.
- Arreglo permanente (fila en `.ci/pendientes/actions/`): que `validate`/`render_hub` fijen `ROUTE_AGES` solos para que
  ningún llamador dependa del orden.
- La rama local `feat/jerarquia-generos` está en `.worktrees/jerarquia-generos` (de otro trabajador); trabajé en
  `.worktrees/pr2728` (rama local `pr2728-fix`, que sigue a `origin/feat/jerarquia-generos`).
