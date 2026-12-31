# Ortografía roja en main: «carátula» (31/12/2026 - 01/01/2027)

## Causa
- Workflow `ortografia.yml`: 2 fallos seguidos en main (runs 53045021228 y 53048251436).
- Último verde 4fd2122d6; primer rojo 127a896d4 (#3596, «Ficha de libro: películas con carátula…»).
- #3596 añadió a `privacidad.html` un párrafo sobre las carátulas de Prime Video y una nota de actualización.
  cspell (dict es-es@3) no conoce «carátula» ni «carátulas». Son palabras correctas (RAE), no erratas.

## Cambios (rama `fix/ortografia-privacidad-amazon`)
- `qa/cspell-propios.txt`: + `carátula`, `carátulas` (arreglo en origen; el check no se silencia).
- Rojos que ya estaban en main y que también habrían tumbado esta PR (ninguna PR abierta los arreglaba):
  - `scripts/entrevista_correo.py:63`: el reemplazo de `re.sub` era una cadena construida (rf'') → lambda
    (`tests/test_re_sub_reemplazo_literal.py`, rojo en main-contratos desde 97e8133bd).
  - `tests/test-social-card-article-specific.py:58`: `git ls-files` a pelo → `arbol_publicado.run`
    (`tests/test_arbol_publicado.py`, roto por #3597 en 405f8dce2).

## Verificado en local
- cspell con la config de CI sobre `**/*.html`: 50 páginas, 0 incidencias (antes: 2 en privacidad.html).
- pytest: puerta rápida (62 ok), test_re_sub_reemplazo_literal + test_arbol_publicado (18 ok),
  test_entrevista_correo (26 ok); salida de `_html` igual (enlace + negrita).
- puerta_previa: primera vuelta (solo el diccionario) con 16/17 ok y el único fallo era test_arbol_publicado, que ya
  venía de main. La segunda vuelta (con los arreglos) pasó de 10 min y la paré: la cubre Actions.
- No ejecutado en local: tests/test-social-card-article-specific.py (puede materializar el catálogo). Lo cubre Actions.

## Pendiente
- Veredicto de la PR y del run despachado de ortografia.yml sobre la rama (lo sigue el jefe).
- Fila abierta `.ci/pendientes/actions/2027-01-01-ortografia-roja-en-main-3596-anadio-cara.md`: cspell no corre en
  las PR, solo tras el push a main. Arreglo permanente por decidir (no se tocan workflows sin encargo).
