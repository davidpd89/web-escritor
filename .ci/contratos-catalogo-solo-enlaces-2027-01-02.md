# Contratos del catálogo: los contratos de enlaces ya no trocean la ficha entera (02/01/2027)

## Problema
`contratos-catalogo.yml` en rojo en main: runs 53280809536 (89400c6a1), 53287011336 (96748c933) y 53294439975 (b612e85a1).
Último verde: 53276615875 (1235374c3, 09:10).

- 53280809536: TIEMPO `test-public-semantic-references.py` (900 s).
- 53287011336: TIEMPO `test-reading-amazon-primary-destination-parity.py` (900 s).
- 53294439975: FALLA `test-reading-publisher-navigation-parity.py` (destino `/recomendaciones/editoriales/autoedicion/`
  y otros inexistentes). Es otra causa, de datos o de render; #3750 («enlaces de editorial cifrados», cabeza de main)
  parece tratarla. Queda pendiente de confirmar con el run 53300426945 de main.

Tiempos: pytest 805 → 1279 s y scripts 852 → 1609 s del verde al rojo. No hay un commit culpable único: las PR
#3726/#3738/#3740 hicieron las fichas más pesadas y los scripts que recorren las fichas quedaron al límite de 900 s.
Cada run cae por tiempo en uno distinto.

## Causa (de clase)
Cinco contratos recorren todas las fichas de libro y solo miran `<a>`, pero tokenizaban la página entera:
primary-destination, edition-links, publisher-navigation, release-calendar-cross-parity y
test_published_book_external_opener_security. Existía `HTMLParser.SOLO` (27/12) para esto, pero no lo usaban.

## Cambio
- `SOLO = ('a',)` en los cinco parsers (mismos eventos dentro de `<a>`: lo garantiza `SoloEtiquetas` en
  `tests/test_html_eventos.py`, que en CI compara con fichas reales).
- Trinquete `test_contratos_de_fichas_que_solo_miran_enlaces_declaran_solo`: todo contrato que recorre las fichas
  y solo compara `tag` con 'a' tiene que declarar SOLO.

## Verificado (en local)
- `tests/test_html_eventos.py`: 12 passed. Con los cinco ficheros de main, el trinquete falla y nombra los cinco.
- Las 4 pruebas obligatorias antes del push: 63 passed.
- Página sintética de 81 KB: 32,4 → 7,2 ms por página, con los mismos 40 enlaces.
- `puerta_previa.py` (15 contratos): superó los 10 min y la paré. La cubre Actions, porque aquí no está el árbol generado.

## Pendiente
- Veredicto del dispatch de `contratos-catalogo.yml` sobre la rama (lo sigue el jefe).
- Confirmar el rojo de publisher-navigation en main tras #3750.
- Otros ~25 contratos de enlaces fuera de las fichas de libro (zonas, radar, shell) siguen sin SOLO. Son candidatos
  si vuelven a acercarse al límite.
