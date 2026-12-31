# Contratos del catálogo en rojo por tiempo (31/12/2026)

Rama `fix/contratos-catalogo-tiempo` (PR y run despachado: en el cuerpo de la PR y en la salida del trabajador).

## Causa
- Runs rojos 52918780983 (e3910f93a) y 52919836930 (9614fa52d): no hay ningún assert. `test-published-jsonld-integrity.py`
  y `test-public-semantic-references.py` quedan «sin terminar en 900 s» (`SCRIPT_LIMITE` de `check-reading-data.py`).
- No viene de ningún commit. El mismo patrón ya salió en 52870306066 (d5c90c27c) y 52804340345 (d4fdcd998), y el commit
  siguiente volvió a verde. En los rojos, todo lo paralelo tarda ~1,8× más (unitarios: 675 s → 1149-1220 s; scripts:
  737 s → 1371-1527 s), mientras que «Materializar» (en serie) tarda lo mismo. Es variación del runner: la imagen es la
  misma, ubuntu-26.04 20261214.36.1, en verdes y en rojos. Los dos scripts gastaban ~480 s en verde, sin margen.

## Cambios
- `tests/test-published-jsonld-integrity.py`: antes recorría en serie las ~71.000 páginas; ahora `analizar_pagina` +
  `repartir`, con un proceso por núcleo en Actions (en local, en serie). El catálogo (`libro_de`) solo lo carga el proceso
  principal: los Book con traductor o ilustrador vuelven a él.
- `scripts/jsonld_reglas.py` (`paridad`): `visible(html)` se calcula una vez por página (antes, dos veces por precio y una
  por fecha, en el Book y en cada workExample).
- `scripts/html_eventos.py`: la caché comprime con zlib de nivel 1 (≈4 ms por ficha frente a ≈11 con el 6; 19 KB frente a
  16; leer cuesta lo mismo). Abarata la primera pasada del semántico y de cualquier contrato con la caché fría.

## Verificado (local)
- Con las 1.501 fichas locales, `analizar_pagina` da los mismos fallos que el código de origin/main (96, idénticos).
- Camino en procesos (`GITHUB_ACTIONS=true`, spawn de Windows) con un sitemap temporal de 200 fichas: pasa, y con un
  bloque sin `@context` falla, nombrando la URL y el bloque.
- Unitarios del fichero (Reglas, PersonasConFuente) en verde. «Antes de cada push», más test_html_eventos*,
  test_jsonld_organizacion_autora: 77 passed.
- puerta_previa: 228 contratos afectados → los cubre Actions.
- Se probó a quitar los `.lower()` del semántico y no se notaba (el ruido del equipo lo tapaba): descartado.

## Pendiente
- Ver en verde el run de `contratos-catalogo.yml` despachado sobre la rama y los siguientes de main (lo sigue el jefe).
- Main ya estaba rojo, sin relación con esto («Contratos en main» 52920505217, y siguen rojos en 6e4f179):
  `test_pruebas_todas_se_ejecutan` (test_reading_normalizar.py), `test_generos_retirados` (novela) y
  `test-ci-content-lane` (atlas-literario sin glob del publicador).
- Si el semántico vuelve a rozar los 900 s: abaratar su `handle_starttag` (el camino caliente según cProfile).
- Fila: `.ci/pendientes/actions/2026-12-31-contratos-del-catalogo-test-published-js.md`.
