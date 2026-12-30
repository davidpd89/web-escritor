# 0015 — La primera pulsación del catálogo se publica ya calculada

Estado: Aceptada
Fecha: 2026-12-29

## Contexto

Al pulsar «Novela» en `/recomendaciones/`, el navegador bajaba el índice de los 44.488 libros, lo leía, preparaba una
ficha en memoria por libro, filtraba y contaba. Medido el 29/12/2026 en la web publicada: 1,9 s hasta ver las tarjetas en
un PC libre, 2,7-3,3 s en uno cargado y unos 5,3 s en un móvil (procesador 4 veces más lento). Los toques siguientes ya
son rápidos: lo caro es la puesta en marcha, y cae justo en la primera impresión.

El resultado de esa pulsación es siempre el mismo para todo el mundo hasta la siguiente publicación.

## Alternativas

1. **No hacer nada.** La espera crece con cada carga de libros.
2. **Marcar «Novela» por defecto.** Baja la espera de un tipo y esconde el resto; cambia el diseño. David lo deja como
   último recurso.
3. **Filtrar en el servidor (Worker con base de datos).** Sirve para cualquier combinación, pero añade una pieza que
   puede caerse, consume cupo por visita y obliga a mantener dos motores de filtros que den lo mismo.
4. **Publicar hecho el resultado de cada botón de arriba** y seguir calculando el resto en el navegador.

## Decisión

La 4. `catalogue_first_tap_files` escribe `recomendaciones/tarjetas/inicio-<tipo>.json` por cada botón de la fila de
arriba: versión, total, recuento de sus hijos y las tarjetas de la primera página, copiadas de las páginas estáticas. El
JS los pide con la página en reposo y los pinta en el mismo clic. El índice se lee después; al llegar, `apply()` calcula
lo de siempre y, como coincide, no repinta.

Solo se usa partiendo de los filtros sin tocar y con un único tipo marcado. Cualquier otra combinación espera al índice.

## Motivo

Quita la espera donde se nota sin tocar el diseño ni añadir un servicio, y si falla se queda en lo que ya había.

## Consecuencias

- La lista, el recuento, los subgéneros, el paginador y la dirección cambian en el clic, sin depender del índice.
- Hay dos sitios que calculan lo mismo: Python al publicar y el JS al filtrar.
- Si un fichero falla o es de otra versión se ignora y el filtro funciona con el índice, como antes.
- Unos diez ficheros más por publicación, dentro de una carpeta que ya se publicaba.

## Control automático

- `tests/test_catalogue_index.py`: los ficheros dan lo mismo que filtrar el índice a mano.
- `qa/catalogo-primer-toque-al-momento.mjs`: con el índice bloqueado, lo pintado es lo del filtro completo.

## Cuándo revisarla

Si la vista por defecto pasa a depender de la visita (precio, país), si se añaden filtros a la fila de arriba o si el
índice deja de caber en el navegador; en ese caso, la alternativa 3.

## Fuentes

- Medidas del 29/12/2026 en Edge, con la web publicada y el código nuevo servido por `qa/proxy-publicada.mjs`: de pulsar
  «Novela» a ver tarjetas y subgéneros, 2,7 s antes y 0,12 s después en PC; 0,4 s en un móvil simulado (procesador 4 veces
  más lento). Muestra de un equipo con poca memoria libre: vale la comparación, no la cifra exacta.
- Prueba: `qa/catalogo-primer-toque-al-momento.mjs`. Lección: `config/lecciones/primera-pulsacion-espera-al-indice.json`.
