# Check content indexes rojo por KeyError 'saga_amazon' (25/12/2026)

- Rojo desde e2de0316d (#3056, sagas: huecos por título), run 51735412949; último verde 82a5c7e2c (run 51734083595).
- Causa: `build_amazon_sagas` mete en la página de saga tomos sin `saga_amazon` cuyo título dice la serie y el número
  («Diario 2: días de perros»). Su ficha leía `b['saga_amazon']` en `render_book` (comparación del isPartOf) y en
  `_start_saga_item` (número de la entrega) → `KeyError` y 17 fichas sin pintar → `build-reading-catalogue.py` rc=1.
- Arreglo en origen (`scripts/build-reading-catalogue.py`): el isPartOf compara con `.get`, y el número sale de la
  entrega de la página de saga que contiene la ficha.
- Test nuevo: `tests/test_paginas_saga.py::test_ficha_del_hueco_por_titulo_se_pinta_sin_saga_amazon` (falla sin el
  arreglo con el mismo KeyError; pasa con él).
- Verificado en local: test_paginas_saga, test_orden_sagas, test_ficha_por_donde_empezar y los 4 de «antes de cada
  push» (93 pasan); `import-reading-sheet.py --check` OK. `puerta_previa.py` pasó de 10 min (incluye contratos de
  catálogo entero): parada, la cubre Actions.
- Pendiente: run de content-index-check.yml en la rama y fusión por auto-merge (URLs en la salida de la sesión).
