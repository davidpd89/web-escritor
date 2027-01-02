# 0011 — Amazon por páginas enteras: listados, ficha sin scroll y página de autor

Estado: Aceptada
Fecha: 2026-12-21

## Contexto

La API de Creators da precio y ASIN, pero no da la edad, la serie, las categorías de Amazon, la sinopsis
completa, el PVP, la biografía del autor ni las reseñas. El lector Edge (#2616, `scripts/amazon_edge.py`) abría
cada ficha y hacía scroll como una persona; el scroll no aportaba nada y cada libro costaba una visita.

Huecos del catálogo el 21/12/2026 (28.274 libros publicados):

| Campo | Libros con dato | Hueco |
|---|---|---|
| `sinopsis_completa` | 5.555 | 80 % |
| `edad_recomendada` | 293 | 99 % |
| `pvp_centimos` | 841 | 97 % |
| serie y número | 0 | 100 % |
| categorías de Amazon | 0 | 100 % |
| biografía de autor en español | parcial (Wikidata) | alto |

Sondeo del 21/12 con el Edge lector (puerto 9275), sin scroll ni clics, guardando HTML, XHR y scripts:

1. **Listado de búsqueda** `/s?i=stripbooks&rh=n:599364031&s=date-desc-rank`: 16 libros por página (más dos
   patrocinados), con hasta 400 páginas y más de 100.000 resultados, ordenados por fecha e incluidas las
   novedades futuras.
2. **Ficha** `/dp/ASIN` recién cargada: todo lo de la tabla de abajo ya está en el HTML.
3. **Página de autor** `/e/ID`: un JSON en el HTML con la biografía completa y hasta 112 libros estructurados.

## Inventario de campos

### Listado (`[data-component-type="s-search-result"]`, 16 por carga)

| Campo | Selector o dato | ¿Sirve? | Uso |
|---|---|---|---|
| ASIN | `data-asin` | sí | clave; casa con ISBN-10 |
| Título | `h2` | sí | alta de novedades, comprobación |
| Autores con ID | enlaces `/e/<ID>` | sí | casa el autor con su página de autor |
| Traductor | texto «(Traductor)» | sí | ficha |
| Fecha de publicación | texto de la tarjeta | sí | prioridad de fechas (hoy > semana > futuro > pasado) |
| Formatos con ASIN y precio | filas «Tapa dura / Kindle / Audiolibro / Otros formatos» | sí | formatos de compra sin abrir la ficha |
| PVP | «Precio recomendado» | sí | `pvp_centimos` |
| Valoración y número | estrellas | sí, en un tercio de las tarjetas | reseñas |
| Portada | `images/I/<id>._AC_UY218_` | sí | se cambia el sufijo para la alta resolución |
| Patrocinados | `AdHolder` | no | se descartan |

Filtros laterales (`#s-refinements`) que sirven para barrer por trozos y no chocar con el tope de 400 páginas:

- 31 categorías, con nodos como `n:902486031` (Arte) o `n:1349107031` (Fantasía y ciencia ficción).
- Idioma: `p_n_feature_browse-bin:15428535031` es castellano; catalán, euskera y gallego tienen su propio nodo.
- Formato: `p_n_binding_browse-bin` con tapa blanda `831435031`, tapa dura `831436031`, Kindle `1462224031` y
  audiolibro `831429031`.
- Serie: `p_n_feature_nine_browse-bin`, con «forma parte de una serie» `100406363031` y «primero de la serie»
  `100406366031`.
- Precio `p_36`, más de 4 estrellas `p_72` y Kindle+ `p_n_feature_six_browse-bin`.

### Ficha `/dp/ASIN` sin scroll

| Campo | Dónde está | ¿Sirve? | Va a |
|---|---|---|---|
| Formatos con ASIN y precio | `#tmmSwatches`, twister | sí, ya se usa | `formatos_compra` |
| Precio y PVP | `#corePriceDisplay`, «Precio recomendado» | sí | `pvp_centimos` |
| Sinopsis completa | `#bookDescription_feature_div` | sí, ya se usa si falta | `sinopsis_*` |
| Edad de lectura | `rpi-attribute-book_details-customer_recommended_age` | sí | `edad_recomendada` y `fuente_edad_url` |
| Serie y número («Libro 5 de 5») | `rpi-attribute-book_details-series` | sí | serie (campo nuevo) |
| Páginas, idioma, editorial, fecha, ISBN | `rpi-attribute-*` y `#detailBullets` | sí, para contrastar | se comprueba, no pisa |
| Puestos en más vendidos | `#detailBulletsWrapper` | sí | señal de popularidad y categorías |
| Migas | `#wayfinding-breadcrumbs` | sí | categoría de Amazon (campo nuevo) |
| Portada en alta | `data-a-dynamic-image`, `_SL1500_` | sí, ya se usa | `portada_*` |
| Reseñas destacadas | `#cm-cr-dp-review-list` | sí, solo puntuación y número | `resenas` (sin copiar textos) |
| Biografía del autor | `#editorialReviews` y la tarjeta del autor | sí | textos de autor |
| Histograma y «lo que dicen» | carga diferida | no | no se piden |

### Página de autor `/e/ID`

En el HTML viene un JSON con `biography` (el texto completo, a menudo en inglés), la foto en `authorImage` y
`products` con hasta 112 libros. Cada libro trae:

- `asin` y título;
- `bookSeriesInfo`: posición, total y nombre de la serie;
- `bestSellers`: puesto y categoría;
- `bindingInformation` (formato) y `mediaMatrix` (los otros formatos);
- `customerReviewsSummary` (nota y número);
- `marketplaceOfferSummary` (precio);
- `productImages` en alta y baja, con los colores dominantes;
- `byLine`: los colaboradores con su ID.

Uso:

- La biografía se traduce y se mejora al español cuando viene en inglés, por la vía de textos de GPT ya existente.
  Nunca se copia tal cual.
- La foto va a la ficha de autor.
- Los libros sirven para descubrir lo que falta del autor y completar la serie.

## Alternativas

1. **No hacer nada**: seguir solo con la API y la ficha con scroll. Los huecos siguen, y cada libro cuesta una
   visita con scroll.
2. **Ficha por libro sin scroll, sin listados**: arregla la forma de leer, pero sigue costando una visita por
   libro y no descubre novedades.
3. **Listados y páginas de autor para lo masivo, la ficha solo para lo que falta**: igual que Vine
   (`.ci/vine/vine.mjs`). Se abre una página, se lee todo lo que trae y se pasa a la siguiente con ritmo humano.
4. **Endpoints internos** (`twisterDimensionSlotsDefault`, `dram/renderLazyLoaded`): dan menos que el HTML y
   cambian sin aviso.

## Decisión

La alternativa 3. Hay tres fuentes con un solo navegador (el Edge lector del puerto 9275) y ningún scroll:

- **(a) Barrido de listados por fecha**, troceado por categoría e idioma. Sirve para descubrir libros, formatos,
  precio, PVP y fecha. Cada carga trae 16 libros.
- **(b) Ficha sin scroll** solo para el libro nuevo o al que le falta un campo de la ficha: edad, serie, migas,
  sinopsis o portada en alta.
- **(c) Página de autor**: biografía y foto, y sus libros con serie y puesto.

La API de Creators sigue siendo una fuente del precio. Lo de Amazon por página completa la ficha y no pisa un dato
verificado.

Actualización (25/12/2026): las búsquedas de 16 en 16 del lector (`amazon_lotes.py`) son la segunda fuente de precio;
manda el visto más tarde. Detalle en [PROCESO-CARGA-LIBROS](../PROCESO-CARGA-LIBROS.md).

## Motivo

Con 16 libros por carga en los listados y 112 por página de autor, las visitas bajan más de diez veces frente a una
ficha por libro. Además, se parece a alguien que abre una página y la mira, no a una ráfaga de fichas.

## Consecuencias

- **Fase 1, esta PR**: el lector deja de hacer scroll (`mirar()` en vez de `humano()`) y la definición queda
  escrita.
- **Fase 2**: la auditoría aplica al catálogo lo que la ficha ya trae y hoy se tira: edad, serie, migas, puestos
  y PVP. El extractor (`scripts/amazon_edge_extraer.js`) añade el PVP, la portada en alta y el `/e/ID` de los
  autores.
- **Fase 3**: barredor de listados (`scripts/amazon_listados.py`, selectores en `amazon_listados_extraer.js`).
  - Recorre Libros en castellano ordenado por fecha (`s=date-desc-rank`) hasta 7 días atrás. Un departamento que
    llega al tope de 400 páginas se parte al día siguiente en sus hijos del panel «Departamento». El estado de cada
    trozo vive en `.local/amazon-listados/`.
  - El lector del Edge alterna una página de listado y una ficha. El listado se publica como
    `amazon-listados.json` en `catalogo-estado` (fichero ajeno: `guardar()` lo conserva).
  - Por libro, sin abrir la ficha: ISBN (del ASIN impreso), título, autores con su ID `/e/`, fecha, todos los
    formatos con ASIN, precio y PVP, valoración, número de opiniones, distintivo («Más vendido», su tipo
    `BEST_SELLER` y la categoría en la que lo es), edición especial y portada. También los departamentos en los que
    apareció (`nodos`, se suman entre pasadas).
  - `catalogo_amazon.semillas_amazon_listados` mete en la cola de altas los ISBN que no están en el catálogo y cuya
    fecha cae en la ventana de frescura.
  - Pendiente: aplicar a los libros conocidos lo que cambió (precio, formatos, distintivo), cruzar los departamentos
    de Amazon con nuestras categorías y mostrar el distintivo en la web. El distintivo solo sale en la búsqueda por
    relevancia, no en el orden por fecha. Las tarjetas impresas con ASIN `B0…` no dan ISBN.
- **Fase 4**: lector de páginas de autor. La biografía va a la cola de textos para traducirla y mejorarla, y la
  foto a la ficha de autor.
  - Hecho el 21/12 (`scripts/amazon_autores.py`). La página `/stores/author/ID` trae en el HTML lo siguiente, sin
    scroll:
    - la biografía, en el tile `aboutAuthor`;
    - la foto, en `og:image` de `amzn-author-media`;
    - el total de libros;
    - unos 70 libros con lo que cada tarjeta sabe: formato, ASIN de cada formato (bolsillo incluido), saga y
      número, valoración, opiniones, precio, insignia de más vendido con su nodo, y portada.
  - El bucle del Edge lector reparte el hueco entre fichas por turnos: una vez listado, otra vez autor.
  - Los autores que nunca se han leído van primero. Después cada autor se relee al mes.
  - Se publica en la rama catalogo-estado como `amazon-autores.json`.
  - Pendiente: que `reading-author-texts.py` lea las biografías de ahí (`biografias()`) como `datos_conocidos`, y
    que la foto y los libros entren en la ficha de autor y en el catálogo.
- **Qué vigilar**:
  - Un cambio de maqueta rompe los selectores. Están en un único extractor por fuente, y un test de humo con un
    HTML guardado falla si un campo clave queda vacío.
  - Si Amazon pide captcha, el lector para y espera. No reintenta en ráfaga.

## Control automático

- `tests/test_amazon_edge.py` comprueba que el lector no envía `mouseWheel`.
- En fase 2, un test con un HTML de ficha guardado exige edad, serie, migas y PVP.

## Fuentes

- Sondeos del 21/12/2026: `out/busqueda_fecha`, `out/ficha` y `out/autor` (scratchpad de la sesión). Las cifras
  de arriba salen de ellos.
- Método Vine: `.ci/vine/vine.mjs` y `.ci/vine/crawl.sh`.
- #2616: el lector Edge y el extractor de la ficha.
