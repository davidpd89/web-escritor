# Proceso de carga de libros

Documento maestro, acordado con David el 25/12/2026. Si el código y este documento no coinciden, uno de los dos está mal: se corrige en la misma PR.

**Idea:** cada ficha de Amazon se lee y sus datos se guardan enteros. La carga no busca libros: publica los que ya están leídos.

| Fase | Qué hace | Estado (26/12/2026) |
|---|---|---|
| 1. Listado | Recorre Amazon cada día, por categoría y fecha, y apunta todos los libros | Funciona |
| 2. Ficha | Abre uno a uno los libros que faltan en la web y guarda todo lo que el extractor saca de la página (no el HTML) | Funciona |
| 3. Publicar | Sube los libros leídos que cumplen las reglas de entrada | Funciona: 676 de los 895 libros leídos ya están en la web |
| 4. Actualizar | Cambia en la web solo el dato que ha cambiado | Funciona por lotes; falta que sea dato a dato |
| 5. Textos | La IA escribe el texto propio con la ficha guardada | Funciona aparte; falta darle la ficha guardada |

## Altas abiertas y cómo pausarlas

Reabiertas el 26/12/2026 (David), tras completar los 30.000 libros publicados: ficha de Amazon leída en 30.940 de 31.037. Pausadas del 29/12/2026 al 02/01/2027; David autorizó una sola carga para la noche del 02/01 y el resto se decide con su resultado.

- **Pausa:** añadir `amazon_catalogo.altas_en_pausa` (con el motivo) en `data/reading-intake-config.json` y reiniciar el lector. La respetan el lector y la carga: en pausa solo se leen libros publicados.
- **Dato nuevo del extractor:** cada ficha leída guarda la versión del extractor (`FICHA_V`, en `scripts/reading_amazon_market.py`). Si se sube, cada libro publicado se relee una vez.
- **Cómo se leen los libros nuevos:** de 16 en 16 con `LectorLigero` (`scripts/amazon_edge.py`), sin ejecutar la página ni cargar imágenes. Si Amazon pide un control antirrobots, espera y baja el ritmo.

## Qué libros entran

Se decide en el PC, antes de la carga. A Actions solo llegan los libros en estado `leido`.

| Caso | Estado | Qué se hace |
|---|---|---|
| En español, con editorial (también autopublicados, David 02/01/2027) y con portada | `leido` | Se publica, tenga el ISBN del país que tenga |
| Amazon pone la imagen gris de «no disponible» | `sin_portada` | No se publica. Se vuelve a abrir cuando el listado diario ya traiga portada |
| La portada de Amazon es una miniatura (menos de 220×320), el desplegado entero de la cubierta o «Imagen no disponible» | publicado sin página | Espera a que Amazon ponga una portada válida |
| Autopublicado: lo dice su editorial (KDP, Lulu, Círculo Rojo…, o el propio autor) o su ISBN (978-84-09) | `leido` | Se publica, con «Autopublicado» como editorial y sin página de sello |
| Amazon no dice la editorial | `espera` | No se publica todavía. Se relee cada 7 días y entra si aparece |
| Sin edición en español | `otro_idioma` | No se publica. Se guarda para un futuro catálogo aparte en ese idioma |
| No es un libro de lectura (agendas, cuadernos, colorear), o la ficha es de otro ISBN | `descartado` | No se publica |
| Falta título, autor, fecha o ISBN | `espera` | Se relee al día siguiente |
| Amazon no mostró la página | `error` | Se reintenta al día siguiente |

De todos los que se abren se conserva la ficha. Los que ya se ven agendas en el listado no se abren.

**Orden (David, 26/12): presente, futuro y después pasado, agrupado por autor.** Es el mismo al leer fichas, al publicar y al escribir los textos:

1. Lo que sale de hoy a 7 días; después, semana a semana.
2. Lo salido en los últimos 90 días (`RECIENTE`), lo más reciente primero: el 82 % de los clics de Google es de esos libros. Hasta el 27/12 eran 7 días y faltaban 1.583 de octubre a diciembre. Pasada la primera semana, solo en español y con portada.
3. Del fondo, los más leídos de Amazon (50 opiniones o más, `MUY_LEIDO`), de más a menos opiniones: son los que la gente busca.
4. El resto del fondo, autor por autor y todos sus libros seguidos: primero los autores con un libro más cercano a hoy y, dentro de la misma semana, los más leídos (número de opiniones).

Del fondo solo se leen libros en español, con portada y precio, de autores que ya están en la web o con 50 opiniones o más (`MUY_LEIDO`). Sin esto no entraban nunca «Patria» ni otros 7.358 (medido el 26/12). No se abre más fondo mientras haya 6.000 libros leídos esperando a la carga (`LISTOS_MAX`), y la carga se los lleva todos en una tanda (`altas` en `data/reading-intake-config.json`).

## Fase 1. Listado diario

El lector abre cada categoría de Libros de amazon.es, en español y por fecha. El barrido de categorías hace a diario una vuelta corta (solo por fecha, mientras haya libros por salir o de los últimos 30 días) y cada 30 días una completa, y no empieza dos el mismo día (02/01/2027: una completa son 155.000 páginas y la cuarta solo traía un 0,5 % de productos sin ver).

Los libros de editoriales españolas que la carga aparcó porque la API no daba su materia, su autor o su fecha se preguntan una vez al mes, de 16 en 16 (`amazon_lotes.py`). Entran en el listado y siguen el mismo camino que los demás.

| Dato de la tarjeta | Dónde se usa |
|---|---|
| ISBN o ASIN | Identifica el libro |
| Título, autores, fecha y portada | Tarjeta y ficha |
| Formatos, precio y precio recomendado | Precio, descuento, botones de compra y filtro «Formato y precio» |
| Valoración y número de opiniones | Tarjeta, ficha y «Mejor valorados» |
| «Más vendido» y su categoría | Distintivo de la tarjeta |
| Categoría recorrida | Género y subgénero |
| Edad | Infantil y juvenil |
| Incluido en Kindle Unlimited o Audible | Ficha («Incluido en Kindle Unlimited», con el enlace de prueba) y filtro. En la tarjeta no (David, 25/12). Si en 45 días no se vuelve a ver, se quita |
| Segunda mano desde | No se enseña (David, 25/12) |

No se guarda: entrega, Prime, cuotas, promociones y anuncios.

## Fase 2. Ficha del libro

Entran los libros del listado que no están en la web, en el orden de arriba.

| Dato de la página | Dónde se ve en la web |
|---|---|
| Título, autores, traductor e ilustrador | Tarjeta, ficha y «Ficha técnica» |
| Sinopsis | Ficha, tal cual la da la editorial. Si falta, la busca aparte el trabajo «Sinopsis pendientes» (ver abajo) |
| Editorial, fecha y páginas | Ficha |
| Idioma e ISBN | «Ficha técnica» |
| Peso y medidas | «Ficha técnica» |
| Categorías | Género, subgénero y público |
| Puestos en más vendidos | «Ficha técnica»; el mejor, si está entre los 50 primeros, también en la cabecera |
| Saga y número (también si Amazon la pone como «Parte de») | Orden de lectura y «Siguiente». Si el título nombra la misma serie con otro número, manda el del título. Hay página de saga con 3 tomos, contando los que solo numera el título. El puesto en nuestra lista nunca se usa como número: si falta el libro 1, la ficha y el autor lo dicen, y al entrar se enlaza solo (`scripts/coherencia_sagas.py`, ADR 0014) |
| Edad de lectura | Infantil y juvenil |
| Precio y disponibilidad de cada formato | Botones de compra. Lo que solo venden terceros no se enlaza |
| Comprados juntos y «también compraron» | Los primeros de «También te puede interesar» |
| «También vieron» y relacionados | Completan «También te puede interesar» |
| Página del autor | Se abre a continuación: foto, biografía y todos sus libros, para su ficha de autor |
| Biografía del autor | Material para que la IA escriba su texto; no se copia |
| Reseñas y «Los clientes dicen» | Material para la IA; no se copian |
| Reparto de estrellas (5 a 1) | No se enseña (David, 25/12): bastan la nota y el número de opiniones |
| La misma obra en otros idiomas | Banderas en la portada (3 como mucho y «+N»), filtro «Traducido a» y ediciones dentro de la ficha. Orden: catalán, gallego, euskera, inglés, francés, italiano y el resto (`scripts/idiomas_libro.py`) |
| Imágenes interiores, láminas de la editorial y vídeos | No se enseñan: pesan y no ayudan a posicionar. El texto de las láminas sirve a la IA |
| Otros libros del autor | Carrusel en la ficha y lista en la página del autor |

**Orden de la ficha en la web (David, 26/12):** portada, título, autor, nota y etiquetas; caja de formatos y precios con el botón de Amazon y los de Kindle Unlimited y Audible; sinopsis con «Leer más»; tira de datos (páginas, edad, idioma…); pestañas; la saga en orden; comparador de ediciones; ficha técnica con el ISBN; reseña; «Quien miró este libro también vio»; Telegram; otros libros del autor; sobre el autor; «También te puede interesar»; los más vendidos de su categoría; y preguntas frecuentes, donde va plegado nuestro texto y la nota de afiliación. En móvil, al pasar de largo el botón de compra aparece una barra fija con él. Un carrusel de Amazon o de más vendidos sale con cinco libros o más, y ningún libro se repite entre ellos. Diseño en `assets/ficha-libro.css`; contrato en `tests/test_ficha_por_bloques.py`.

**Ritmo:** 3 de cada 4 turnos del lector son para los libros que faltan, 16 por turno; el resto, para listados, autores y actualizaciones.

**Solo los próximos 6 meses** (David, 26/12): lo que sale más tarde no se lee ni se publica hasta que se acerque. Quedan fuera también las fechas de relleno de Amazon (2030, 2078, 2079).

**Si la carga no quiere un libro leído:** a los 7 días se vuelve a leer su ficha. A muchas preventas Amazon les pone más tarde la encuadernación o la categoría buena («Libros de texto» suele ser provisional). Del fondo, a los 90 días.

**Sinopsis pendientes** (`reading-sinopsis.yml`, cada noche): pide a todostuslibros la de todos los libros que no la tienen, sin ocupar el turno de la carga, y las guarda en `sinopsis.json` (rama `catalogo-estado`). La carga siguiente las coloca todas de golpe, también en los libros nuevos.

**Recursos oficiales** (`reading-recursos.yml`, cada noche; `scripts/recursos_oficiales.py` y `scripts/recursos_almacen.py`): enlaces a la ficha de la editorial, el primer capítulo, el avance de la obra y la guía de lectura. Nunca se copia ni se aloja nada. Editoriales: Penguin, grupo Planeta y Milky Way, por su mapa web público; una petición por segundo y sin IA. Solo se acepta lo que enlaza la ficha que declara ESE ISBN: que la dirección responda no basta (Penguin da 200 en `/fragmento` aunque no exista). Cada recurso lleva `tipo`, `url`, `ambito` (`edicion` u `obra`), `fuente_url` y `fecha_verificacion` (el día en que se vio por primera vez o cambió; la última comprobación es `mirado`, en `recursos.json` de la rama `catalogo-estado`). El avance de una serie es de la obra y la ficha del libro lo dice («Leer un avance de la obra»). Los libros que entran por Penguin o Planeta los traen ya de la ficha con la que entran; a los demás se los pone la carga siguiente, sin red. Vigencia: se vuelve a cada ficha a los 3-5 meses (a los 10 días si el libro es reciente o futuro y aún no hay nada que leer) y se retira lo que ya no enlaza o cuyo destino ya no existe (404, 410 o devuelto a la portada). Si en una pasada una editorial «pierde» recursos en 20 libros o más y son la mayoría de los revisados, se entiende que ha cambiado su web: no se retira nada y el workflow falla con aviso. Con menos de 20 sí se retiran, y vuelven solos cuando la ficha los recupera. Las entrevistas sobre un libro salen de las fuentes ya documentadas de su autor (`data/reading-author-texts`), sin búsqueda propia. Añadir una editorial = su lector y su dominio en `recursos_oficiales.py`, su índice en `recursos_almacen.py` y su prueba en `tests/test_recursos_oficiales.py`.

**Categoría de Amazon → género de la web** (`to_record` en `scripts/catalogo_amazon.py`): se prueba de lo más concreto a lo más general y ningún libro con categoría de Amazon se queda sin género. Amazon repite muchas categorías con otro nombre («Libros de humor para niños» junto a «Infantil > Humor»): cuentan una sola vez. El manga shōnen, shōjo, seinen y josei no es infantil aunque Amazon lo ponga también ahí. Solo va a revisión lo que está únicamente en «Libros de texto». Medido el 26/12 con 3.000 fichas: de 147 sin género a 3.

**Coherencia de la categoría** (`scripts/coherencia_clasificacion.py`, ADR 0013): al construir la web, la categoría de Amazon se contrasta con lo que ya se sabe del libro (veredicto, colección escrita en el título y segunda opinión, en ese orden). Si es incompatible, se corrige en todas las salidas a la vez; el dato de Amazon no se toca. No bloquea la carga: lo dudoso se publica y pasa al principio de la cola diaria de veredictos. Para ver qué se corrigió en un libro: `python scripts/coherencia_clasificacion.py --libro ID`.

**Lo que la carga rechaza** vuelve a `pendientes.json` con su motivo («rechazado al aplicar: sin portada») y se reintenta solo.

No se guarda: patrocinados, historial de navegación, entrega y garantías.

Un dato que no conocemos no para nada: se apunta en `campos-nuevos.json` (y en `amazon-fichas.json`) con un ejemplo, para revisarlo a mano.

De los libros relacionados solo se enlazan los que están en la web. Se añaden en la publicación siguiente a la del libro.

## Fase 3. Publicar

1. El lector sube cada hora los libros en estado `leido` a `amazon-fichas.json` (rama `catalogo-estado`), sin opiniones ni biografías porque la rama es pública.
2. La carga los pasa al formato de la web con las reglas de títulos, autores, categorías y obras repetidas.
3. Un libro que falla se aparta con su motivo y no para a los demás. Si lo que falla es una prueba del código y no un libro, se avisa y la carga sigue.
4. Se abre la PR, se prueba una sola vez, se fusiona y se despliega.

Una carga que se corta deja sus libros guardados en una rama `automation/reading-datos-*`. La siguiente recoge todas las que haya, las junta en una y las publica en un solo viaje: comprobar el catálogo cuesta más de una hora, con 60 libros o con 700. Si un libro está en varias, vale el dato más reciente.

Si una carga acaba aplazada (no le queda tiempo para la última vuelta), se relanza sola con sus datos guardados, también de día, dos veces como mucho.

Si hay una carga esperando, los trabajos de autores y precios guardan lo suyo y le ceden el turno.

La carga usa el código que había en main al empezar: un cambio posterior no la para.

Si el PC lleva más de 3 días sin subir fichas, la carga avisa y busca como antes.

## Fase 4. Actualizar

Lo que el listado dice de un libro publicado se aplica en la publicación siguiente: precio, valoración, formatos y fecha de publicación (esta, solo si la tarjeta es la de su ISBN); la portada, solo si la nuestra es generada. Los libros nuevos pasan a la fase 2.

La ficha de un libro publicado se relee además cada 7 días (`AUDIT_AFTER`): los puestos de más vendidos caducan a los 9 días y el precio del audiolibro solo está en su ficha.

Hay dos fuentes de precio: la API de Creators (workflow «Precios Amazon», cada día en GitHub) y las búsquedas del lector.

**Precios, formatos y valoración de lo publicado** (`scripts/amazon_lotes.py`): el lector pregunta a Amazon por los libros de la web de 16 en 16, en una sola búsqueda con sus ISBN. Cada libro, cada 2 días, porque la web deja de enseñar un precio a los 3 días de comprobarlo. Medido el 25/12: encuentra 233 de 240, unos 20.000 libros por hora.

Manda el precio visto más tarde, siempre que sea del mismo formato y edición. El del audiolibro solo sale de su propia ficha, el de compra: la tarjeta del listado da el de socio de Audible, un 30 % menos. Sin esa ficha leída, el audiolibro va sin precio.

El precio en papel de un revendedor, muy por encima del de catálogo o del resto de formatos, no se enseña (`price_outliers` en `scripts/reading_amazon_market.py`).

## Fase 5. Textos

La IA escribe «Para quién es» y el resto del texto propio a partir de la sinopsis. Un libro se publica sin esperar a su texto, y entra en la cola de la IA cuando tiene sinopsis: sin ella no se le pide texto, porque solo podría repetir el título y las páginas.

En la misma respuesta la IA da también:

| Dato | Para qué |
|---|---|
| Género, público y temporada | Segunda opinión sobre la clasificación de Amazon |
| Tono (uno o dos de 12) y temas (de dos a cuatro) | Juntar libros parecidos. Se guardan y no se enseñan |

La primera frase de «Para quién es» es la descripción que sale en Google. Solo en los textos escritos desde el 25/12/2026; el resto conserva la anterior hasta que se renueve.

Escriben a la vez Meta, Gemini, ChatGPT y Copilot, cada una con lotes distintos y varios lotes por conversación. Primero lo que sale hoy y los próximos lanzamientos, después lo ya publicado; cada lote junta los libros de un mismo autor. Ritmo medido el 25/12: unos 800 libros por hora. Un Edge de la IA o del lector que pasa de 400 MB en su proceso gráfico se renueva solo (`scripts/edge_memoria.py`). Si el PC tiene menos de 1.300 MB libres, la IA espera. Los textos se publican a las 8, 14 y 21 h.

Cada texto pasa un verificador. Los rechazos se guardan con su motivo, y antes de poner o endurecer una regla se mide con textos reales cuántos buenos rechazaría: `python scripts/banco_reglas_textos.py`.

La sinopsis de la editorial no se reescribe: se deja entera y se añade texto propio. Medido con Search Console (24/11 a 21/12, libros comparables de la web): con texto propio, 950 clics por mil fichas frente a 711; con la sinopsis entera, 30 impresiones por ficha frente a 20 sin ella. Son comparaciones, no un experimento.

Al escribir la ficha de un autor sin página en Amazon ni biografía, la IA recibe la nota que su editorial puso en la ficha de uno de sus libros (`biografia_editorial`). Está en 88 de 400 autores mirados el 27/12. Los que tienen esa nota y un libro reciente se escriben antes que el resto de autores sin identificar.

De las fuentes que da la IA para un autor o un sello solo valen las que hablan de él: ni esta web, ni la portada de un sitio general, ni la página de otra persona. Las frases sobre lo que no se encontró («No constan premios…») se quitan, salvo que traigan además un dato (`scripts/texto_fuentes.py`). La construcción aplica lo mismo a lo ya publicado.

## Pendiente

1. Ver la primera carga nocturna con el orden nuevo.
2. La carga que acabe sin publicar habiendo libros listos termina en rojo.
3. Libros sin edición en español: recorrer también los listados de otros idiomas y guardarlos para un catálogo propio de cada idioma.
4. Fase 4 dato a dato y fase 5 con la ficha guardada entera (opiniones, biografía), no solo con la sinopsis.
5. Sinopsis que todostuslibros no tiene (4.979 el 25/12): las trae el lector de Amazon, que va por ellas empezando por los libros más cercanos.

## Dónde está cada cosa

- Listado: `scripts/amazon_listados.py`. Datos: `%LOCALAPPDATA%\amazon-listados-estado\fondo.jsonl`.
- Ficha, reglas de entrada y estados: `scripts/amazon_fichas_completas.py`. Datos: `completas/` y `nuevos.json` en `%LOCALAPPDATA%\amazon-fichas-estado\reading-amazon-audit`. No se suben a git.
- Publicar: `scripts/amazon_ficha_item.py` y `scripts/catalogo_amazon.py`. Se activa con `altas_de_fichas` en `data/reading-intake-config.json`.

## Comprobado

- 25/12/2026, fase 1: 73 tarjetas de 4 listados. Faltan en la web 1.380 libros, contando desde el 18/12.
- 25/12/2026, fase 2: 30 libros de los que faltan. Los 30 con título, editorial, fecha, páginas y categorías; 29 con autor, 28 con sinopsis, 28 con precio y 22 con portada. Con las reglas de entrada: 5 se publican, 16 autopublicados, 7 sin portada, 1 en espera y 1 descartado.
- 25/12/2026, inventario: 321 bloques distintos en 8 páginas enteras de libros muy diferentes. Todo lo que habla del libro se guarda, menos las fotos y vídeos que suben los clientes y la muestra de audio.
- 25/12/2026, fase 3: 735 libros ya preparados esperaban en 10 ramas y cada carga recogía una.
- 25/12/2026, fase 3, sin publicar: 12 fichas. 2 completas, 4 sin portada, 3 agendas o métodos de idiomas, 2 libros de texto y 1 sin género claro.
- 26/12/2026, audiolibros: 322 de 1.094 enseñaban el precio de socio. 466 corregidos y 369 sin precio hasta leer su ficha (#3162, #3166).
- 26/12/2026, autores: 205 libros con la firma unificada. Tras el repaso, 0 publicados incumplen las reglas de la carga (antes, 75).
- 26/12/2026, carga: 107 min de repasos sin altas y 23 min la vuelta de montaje (antes, entre 45 y 90).
- 26/12/2026, lector rápido: 31 libros nuevos leídos de las dos formas. Mismo resultado en los 31; solo faltan los carruseles de relacionados. Tardó 9 segundos.
- 26/12/2026, cola: 278 libros por salir, 161 de los 7 últimos días y 22.181 de fondo.
- 26/12/2026, fase 3, sin publicar: de 207 leídos que no estaban en la web entrarían 130. Los demás: 37 sin encuadernación en Amazon, 14 con categoría de estudio, 11 ediciones de una obra ya publicada y 14 que no son libros de lectura o son de biblioteca.
