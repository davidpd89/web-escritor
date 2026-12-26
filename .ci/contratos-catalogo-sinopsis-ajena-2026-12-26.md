# Contratos del catálogo en rojo por #3218: sinopsis de otra obra (26/12/2026)

## Problema
- `contratos-catalogo.yml` en rojo en main: runs 51957648038 (d4e701bdb), 51960952558 (b3c12898f) y 51965738923 (fb9981d58).
  Último verde: 51951040630 (d943ecb69).
- Fallaba `tests/test_sinopsis_repetida_smoke.py` (2 tests): 15 libros con la sinopsis larga de otra obra de otro autor,
  entre ellos los dos casos reales del 16/12 (`isbn-9791388495380` con la de «Hirayasumi 10», `isbn-9791387593391`).

## Causa
- Lo rompió d4e701bdb (#3218, «sinopsis recuperadas»): recuperó 256 sinopsis de Amazon (`sin_cola`) y las escribió en
  `data/reading-catalogue/libros/*.json` con un script suelto, sin pasar `reparar_en_origen.reparar_de_lote`, que la
  carga y la publicación de Amazon (`reading-amazon-audit.py apply_records`) sí pasan.
- La PR entró en verde porque `puerta_previa.py` («Contratos de lo tocado») no elegía esos contratos: nombran
  `data/reading-catalogue.json`, no los trozos de `libros/`.
- Los datos ya estaban limpios en la cabeza de main: los quitó «Actualizar artefactos generados» (446a199cd, #3232).

## Arreglo en origen
- `scripts/puerta_previa.py`: si la PR toca un trozo del catálogo, elige siempre los contratos de las reglas de lote
  (`CONTRATOS_DE_LOTE`: sinopsis repetida y grafía de editorial; ~10 s cada uno) y no los recorta al pasar del umbral.
- `tests/test_puerta_previa.py`: caso nuevo con un trozo tocado y el recorte.

## Verificado (en local)
- `tests/test_puerta_previa.py` 16 ok; `test_sinopsis_repetida_smoke.py` y `test_editorial_grafia_unica.py` ok sobre la
  cabeza de main; `python scripts/puerta_previa.py` en verde.
- Último rojo de «Contratos en main tras fusionar» (51963999273, `test_catalogue_index`): pasa en la cabeza de main.

## Pendiente
- Ver en verde `contratos-catalogo.yml` despachado en la rama y la PR fusionada (enlaces en la salida de la sesión).
- Fila: `.ci/pendientes/actions/2026-12-26-contratos-del-catalogo-rojo-en-main-por.md` (marcar [x] al verlo en main).
