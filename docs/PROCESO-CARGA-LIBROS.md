# Proceso de carga de libros

Documento maestro, acordado con David el 25/12/2026. Si el código y este documento no coinciden, hay un fallo en uno de los dos: se corrige en la misma PR.

**Idea:** Amazon se lee una vez, se guarda entero y ya en el formato de la web. La carga no busca libros: publica lo que ya está leído.

| Fase | Qué hace | Resultado | Estado (25/12/2026) |
|---|---|---|---|
| 1. Listado | Recorre Amazon cada día, por categoría y fecha | Documento maestro con todos los libros | Hecha |
| 2. Ficha | Abre uno a uno los libros que faltan en la web | Ficha completa guardada | Hecha: abre primero los libros que faltan |
| 3. Publicar | Sube los libros leídos | Libro en la web | Por conectar con las fases 1 y 2 |
| 4. Actualizar | Cambia solo el dato que ha cambiado | Precio, valoración, etc. al día | Por conectar |
| 5. Textos | La IA escribe «para quién es» y lo demás con la ficha guardada | Texto propio | Funciona aparte |

Reglas para todas las fases:

- Primero lo que sale hoy, después lo futuro por cercanía y al final lo pasado.
- Un libro que falla se aparta con su motivo. Nunca para a los demás.
- Publicar no espera a tener el 100 % de la información: lo que falte se añade después.
- Una carga que acaba sin publicar habiendo libros listos termina en rojo y avisa.

## Fase 1. Listado diario

El lector abre cada categoría de Libros de amazon.es, en español y ordenada por fecha, y guarda todas las tarjetas. Código: `scripts/amazon_listados.py` y `scripts/amazon_listados_extraer.js`. Datos: `fondo.jsonl` en el PC de David.

Lo que trae una tarjeta (revisado el 25/12/2026 en 4 listados y 73 tarjetas):

| Dato | ¿Se guardaba? | Para qué sirve |
|---|---|---|
| ISBN o ASIN | sí | Identificar el libro |
| Título, colección y edición especial | sí | Tarjeta |
| Todos los autores | **no**: solo los que tienen página en Amazon | Tarjeta |
| Fecha de salida | sí | Orden y preventa |
| Portada | sí | Tarjeta |
| Formatos, precio y precio recomendado | sí | Compra y filtro de precio |
| Precio de compra de lo incluido en Kindle Unlimited o Audible | **no**: salía a 0 € y se perdía | Compra |
| Incluido en suscripción | **no** | Aviso en Kindle y audiolibro |
| Precio tachado del audiolibro | **no** | Descuento |
| Valoración y número de opiniones | sí | «Mejor valorados» |
| «Más vendido» y en qué categoría | sí | Distintivo |
| Edad | **no** | Infantil y juvenil |
| Segunda mano desde | **no** | Ficha |
| Categoría recorrida | sí | Género y subgénero |

No se guarda, porque depende del día o de quien mira: entrega, Prime, cuotas, cesta, promociones de Amazon Music y anuncios patrocinados.

La tarjeta no dice quién es autor y quién traductor: el papel de cada uno sale de la ficha (fase 2). Tampoco trae editorial, páginas ni sinopsis.

Cada libro del maestro tiene un estado:

| Estado | Qué significa | Dónde consta |
|---|---|---|
| nuevo | Está en el maestro, no en la web, y su ficha no se ha leído | No está en `nuevos.json` |
| leído | Ficha completa guardada; listo para publicar | `nuevos.json` |
| espera | A la ficha le falta título, autor, editorial, fecha, ISBN o portada; se relee cada día (sin portada, cada 3) | `nuevos.json`, con el motivo |
| descartado | Otro idioma, autopublicado, no es de lectura (agendas, colorear) o la ficha es de otro ISBN | `nuevos.json`, con el motivo |
| error | Amazon no la mostró; se reintenta al día siguiente | `nuevos.json`, con el motivo |
| publicado | Está en la web | Catálogo de la web |

## Fase 2. Ficha del libro

Entran los libros del maestro que salen de hoy en adelante, o salieron en los 7 últimos días, y no están en la web. El lector abre cada uno, espera a que Amazon pinte también los bloques que solo cargan al bajar, y la guarda entera.

- Código: `scripts/amazon_fichas_completas.py` (cola, estados y almacén), `scripts/amazon_edge.py` (navegador) y `scripts/amazon_edge_extraer.js` (qué se copia de la página).
- Datos: un fichero por libro en `completas/` y el estado en `nuevos.json`, dentro de `%LOCALAPPDATA%\amazon-fichas-estado\reading-amazon-audit` en el PC de David. No se suben a git: llevan opiniones y textos ajenos.
- No se abren los que ya se sabe que no entran: autopublicados (David, 23/12), agendas y libros de actividades.
- Orden: primero las editoriales de España (ISBN 978-84 y 979-13), por cercanía de la fecha; después las ediciones extranjeras y los autopublicados.
- Turnos: uno de cada dos es para un libro que falta; el resto, listados y autores.
- Los libros ya publicados se releen sin navegador. Esa lectura trae todo menos «también compraron», el precio de cada formato y los vídeos, y no borra los que ya se tenían.

Lo que trae una ficha (revisado el 25/12/2026 en 8 libros: superventas, preventa, infantil, manga, traducido, bolsillo, autopublicado y clásico):

| Dato | ¿Se recogía? | Para qué sirve |
|---|---|---|
| Título, autores y traductor o ilustrador con su papel | sí | Tarjeta y ficha |
| Sinopsis completa | sí | Ficha |
| Editorial, fecha, páginas, idioma, ISBN, peso y medidas | sí | «Más datos de la edición» |
| Género y subgéneros | sí | Categorías |
| Puestos en más vendidos | sí | Ficha y distintivo |
| Saga y número | sí | Orden de lectura |
| Edad de lectura | sí | Infantil y juvenil |
| Formatos, precios y quién lo vende | sí | Compra |
| Biografía y foto del autor | sí | Material para la ficha de autor |
| Comprados juntos habitualmente | nuevo | Los primeros de «También te puede interesar» |
| También compraron | casi nunca; ahora sí | «También te puede interesar» |
| También vieron | sí | «También te puede interesar» |
| Reparto de estrellas (5 a 1) | no: Amazon cambió su forma; ahora sí | Ficha (diseño por decidir) |
| «Los clientes dicen» | nuevo | Material para el texto de la IA |
| Reseñas destacadas (hasta 14) | en otro proceso; ahora también en esta visita | Material para nuestras reseñas, en la misma visita |
| Otros idiomas de la obra | nuevo | Ediciones (diseño por decidir) |
| Otros libros del autor en el bloque de la editorial | nuevo | Ficha de autor y relacionados |
| Títulos populares del autor | nuevo | Ficha de autor |
| Imágenes interiores, láminas y vídeos de la editorial | nuevo | Ficha (diseño por decidir) |

No se guarda: patrocinados, historial de navegación, entrega y garantías.

Si falta un dato en Amazon:

| Falta | Qué se hace |
|---|---|
| Título, autor, editorial, fecha o ISBN | Queda en `espera` con su motivo y se relee al día siguiente |
| Portada | Queda en `espera` y se relee cada 3 días: sin cubierta no se publica (David, 20/12) |
| Sinopsis | Se busca en todostuslibros por ISBN; si tampoco está, entra sin ella |

## Fase 3. Publicar

Un lote al día con los libros en estado `leído`. Se aplican las reglas que ya existen (títulos, autores, categorías, ISBN), se comprueban los libros nuevos, se abre la PR, se fusiona y se despliega. Las pruebas de la web entera van en la PR, una sola vez.

## Fase 4. Actualizar

El listado del día siguiente se compara con el maestro. Si en un libro publicado cambia el precio, la valoración, la fecha, la portada o un formato, se cambia ese dato y nada más. Los libros nuevos vuelven a la fase 2.

## Fase 5. Textos

La IA recibe la ficha ya guardada y escribe el texto propio. Las reseñas y opiniones de Amazon son material de trabajo: no se copian.

## Comprobación

Cada fase se da por cerrada cuando una muestra real demuestra que recoge todo lo de su tabla. El resultado se apunta aquí con su fecha.

- 25/12/2026, fase 2: 30 libros reales que faltaban, abiertos uno a uno. Los 30 traen título, editorial, fecha, páginas, portada y categorías; 29, autor; 28, sinopsis; 28, precio. Faltan 661 de editoriales de España con fecha desde el 18/12.
- 25/12/2026, fase 1: 64 tarjetas de 4 listados. Con autor, de 49 a 64. Con edad, de 0 a 15. Con segunda mano, 23. Los formatos en suscripción ya traen su precio de compra.
