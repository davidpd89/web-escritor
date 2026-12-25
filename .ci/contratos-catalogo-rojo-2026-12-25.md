# Contratos del catálogo en rojo en main (25/12/2026)

Runs rojos: [51710387192](https://github.com/davidpd89/web-escritor/actions/runs/51710387192) (59f30d901) y [51712873167](https://github.com/davidpd89/web-escritor/actions/runs/51712873167) (00d9c5189).

## Causa
- La carga de Amazon #3016 (8f1fa197) añadió `publico_amazon: infantil` a 218 libros y publicó sin `repair_classification`:
  3 libros (isbn-9788491461173, isbn-9788416337323, isbn-9780692202487) se quedaron sin la etiqueta `infantil` →
  `test_reading_taxonomy_children.test_published_catalogue_has_no_adult_genre_on_children_or_seasons`.
- `test-reading-amazon-edition-links-parity.py` pedía el enlace de bolsillo de 3 fichas cuyo bolsillo no tiene precio
  (la web no pinta esa fila).
- 59f30d901 (#3023) solo es el primer commit en el que corrió el workflow; no lo causa.

## Arreglo
- Código (ya en main, #3032, 03b181713): la auditoría de Amazon pasa `repair_classification` antes de guardar, y el
  contrato de bolsillo se salta los bolsillos sin precio.
- Datos (esta PR): `repair_classification(today='2026-12-25')` sobre `data/reading-catalogue`: 25 libros (los 3
  infantiles + géneros de último recurso y temporadas, lo mismo que haría la siguiente carga).

## Verificado en local
- `tests/test_reading_taxonomy_children.py`: 10 en verde (antes 1 rojo).
- Los 3 bolsillos del segundo fallo tienen `precio_centimos` nulo → los cubre el cambio de #3032.
- Pruebas obligatorias antes del push y `scripts/puerta_previa.py` en verde (130 contratos más los cubre Actions).

## Pendiente
- Ver en verde `contratos-catalogo.yml` en la rama (despachado a mano) y la fusión de la PR por auto-merge.
- Fila: `.ci/pendientes/actions/2026-12-25-contratos-del-catalogo-rojo-25-12-runs-5.md` (pasa a [x] cuando main esté verde).
