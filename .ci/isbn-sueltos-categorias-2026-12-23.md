# ISBN sueltos: ruta de categorías de Amazon para los libros que el listado no alcanza (23/12/2026)

Rama `feat/isbn-sueltos-categorias`. Diseño de David: las categorías salen de Amazon, no de la IA.

## Cambios
- `scripts/amazon_isbn_sueltos.py` (nuevo):
  - **cola**: los ISBN-13 publicados sin `categorias_amazon`, sin ruta en las filas locales del listado
    (`filas_locales` + `arbol_local`) y sin migas en el registro de la ficha; los más cercanos a hoy primero;
    se excluyen 30 días los ya buscados (`.local/amazon-listados/isbn-sueltos.json`).
  - **búsqueda**: `/dp/ISBN-10` (978); si da 404 o el ISBN es 979, `/s?k=ISBN&i=stripbooks` y después la
    ficha del primer resultado no patrocinado, que solo vale si su ISBN-13 coincide.
  - **guardado**: lee las migas con el mismo `amazon_edge_extraer.js` y añade una fila con `nodos` (la miga
    más fina) a `fondo.jsonl` y las migas a `arbol-isbn.json`. Una fila previa del ISBN conserva sus datos.
- `amazon_edge_extraer.js`: `migas_nodos` (el `node=` de cada miga). `migas` no cambia.
- `amazon_listados.arbol_completo`: incluye `ARBOL_ISBN` por debajo del árbol del barrido y del barredor.
- `amazon_listados_aplicar.registro`: una fila que solo trae la ruta (sin formatos) ya da registro con `categorias_amazon`.
- `reading-amazon-audit.py`: `suelto_turn` se ejecuta solo cuando no hay fichas, listados ni autores pendientes.
  Sin tope: lo frenan un captcha o un 429/503 (`performance…responseStatus`) con la misma espera creciente.
  La cola se recalcula al refrescar el catálogo cada 30 minutos. Solo corre en el proceso que lee fichas
  (Edge 9275); se desactiva con `--sin-sueltos`. La pestaña es la del `Lector` compartido
  (`crear_pestana_fondo`, minimizada), y `amazon_edge.py` no se toca (la PR #2749 lo está cambiando).

## Verificaciones
- `tests/test_amazon_isbn_sueltos.py`, 10 tests con datos sintéticos: cola, cadena completa hasta el libro,
  captcha/429/503, 979 por búsqueda, migas ajenas y el bucle (con fichas pendientes no se ejecuta;
  sin otra tarea avanza y el captcha frena). Resultado: pasan.
- Cadena amazon (listados, aplicar, fondo, audit, ficha completa, edge ficha): 114 tests pasados. Los 4
  obligatorios previos al push: 54 tests pasados. Contratos de ficheros nuevos: 17 pasados.
- `puerta_previa.py --lista` da 97 contratos (>50): según la norma no se ejecuta en local y la cubre Actions.

## Cola medida (origin/main 9d89c2c + estado local compartido del barredor)
- Publicados: 28.156. Con ruta por listados: 8.647; con migas en la ficha: 768.
- **En cola: 19.071 ISBN**, de ellos 9.990 con prefijo 979 (pasan por la búsqueda).
- La estimación de unos 10.700 no coincide con este recuento. `amazon_listados_aplicar` cruza solo por
  ISBN-13, mientras que `reading-amazon-rutas.json` (filtros) cruza también por ASIN y añade los
  «aprendidos»: con ese fichero quedan 5.162 publicados sin ruta.

## Pendiente
- CI de la PR. El lector en marcha (PID 29432, `wt-amazon-edge-lector`) solo toma el cambio al reiniciarse con main.
- Mientras haya fichas que repasar (cada 7 días), el lector rara vez queda libre: la cola avanzará despacio.
- Comprobar en real que las migas de amazon.es traen `node=` en el enlace. Si no lo traen, el resultado será
  `sin_migas` y no se guarda nada falso.
