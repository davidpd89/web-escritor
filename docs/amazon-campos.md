# Amazon: todo lo que se puede sacar, lo que sacamos y lo que falta

Documento de control para David. Cada fila es un dato que Amazon enseña (o lleva escondido en la página). La columna
**David** es tuya: marca `[x]` cuando lo hayas comprobado en la web o en los datos, o escribe al lado lo que falte.
Lo de «Cobertura medida» (al final) no lo escribo yo: lo saca un script de los datos guardados, así que si digo que
algo se captura y no está ahí, se ve.

Leyenda de estado: ✅ se captura, se guarda y se usa · 🟡 se captura o guarda pero no llega a la web · ❌ no se captura.

Origen de cada dato: `scripts/amazon_listados_extraer.js` (listados /s), `scripts/amazon_edge_extraer.js` y
`scripts/reading_amazon_market.py` (ficha /dp/), `scripts/reading-amazon-audit.py` (qué pasa al catálogo).
Decisión de arquitectura: [ADR 0011](decisiones/0011-amazon-fuentes-edge.md).

## 1. Cómo se recorre Amazon (orden y ritmo)

1. **Listados primero, todo el día.** El Edge lector (puerto 9275, tarea `web-escritor-amazon` a las 00:10, 23,5 h)
   recorre los listados de Libros en castellano ordenados por fecha, departamento a departamento. Cada página trae
   ~16 libros completos sin abrir ninguna ficha (portada, precios de cada formato, valoración, insignia, autores).
   Sin scroll: la página se toma entera de una vez, como Vine.
2. **Orden de fechas:** hoy → esta semana → lo que sale después → lo pasado reciente (7 días). Lo que ya está y no
   cambia no se vuelve a pedir.
3. **Fichas /dp/ solo para lo que el listado no da:** sinopsis, edad, páginas, saga, migas (categorías), más vendidos
   en su categoría, relacionados. Primero los libros sin sinopsis y más cercanos a hoy.
4. **Cambios:** cada pasada compara con lo guardado (`fusionar`): un libro nuevo entra en la cola de altas con su
   fecha; un precio o formato que cambia se actualiza; lo que no cambia no se toca.
5. **Fondo de catálogo (todo Amazon, 24 h):** cuando las novedades del día terminan, el mismo barredor sigue con
   todo Libros en castellano, sin corte de fecha: baja por el árbol de departamentos hasta las hojas (cada libro
   queda en su categoría más fina) y recorre cada hoja del más nuevo al más viejo. Al acabar el árbol empieza otro
   ciclo, que es el de mantenimiento (precios, opiniones, formatos, libros nuevos). Todo se guarda en
   `.local/amazon-listados/fondo.jsonl` (una fila homogénea por libro, la misma que la de novedades) y se sube una
   vez al día, comprimido, a la release `amazon-fondo`. Las filas de libros del catálogo y las novedades van además
   a `amazon-listados.json` (rama `catalogo-estado`), y el árbol de categorías con nombres y padres a
   `amazon-categorias.json`, para cruzarlo con las nuestras. `--sin-fondo` lo apaga.
6. **Del listado a la web:** cada publicación de la auditoría (`reading-amazon-audit.py publish`) convierte las filas
   de novedades y fondo de los libros del catálogo en registros como los de la ficha
   (`scripts/amazon_listados_aplicar.py`) y los aplica por el mismo camino: formatos con su ASIN, precio donde falta,
   PVP, valoración con su número de opiniones y portada real donde la nuestra es generada. La ficha manda; el
   listado rellena y renueva la valoración si la vio después. El bolsillo nunca ocupa la tapa blanda.
   Los departamentos donde se vio cada libro, con el árbol de nombres del barredor, quedan en el libro como
   `categorias_amazon` («Infantil > Fantasía», solo las rutas más finas). Si dominan las ramas infantiles, el libro
   recibe `publico_amazon`. Los textos (`reading-texts.py`) los reciben como evidencia para clasificar sin deducir, sin
   rehacer los textos ya escritos (no entran en la huella).
   Los filtros (Tipo > Género > Subgénero) salen de esas mismas rutas: `amazon_rutas_catalogo.aplicar_migas` las
   convierte con la tabla `migas` de `data/reading-amazon-rutas.json` en el generador y al construir (24/12, ADR 0012);
   lo que aún sale de las categorías de antes queda marcado en `heredadas`.

## 1 bis. Del barrido a la carga nocturna (desde el 22/12/2026)

1. **Barrido rápido → fondo.** Automático: el barredor, al publicar por primera vez cada día, importa lo nuevo de
   `.local/amazon-barrido/tarjetas.jsonl` del checkout principal (`importar_barrido`) antes de los carriles. A mano:
   `python scripts/amazon_listados.py importar .local/amazon-barrido/tarjetas.jsonl
   --estado .local/amazon-barrido/estado.json` pasa cada tarjeta por la misma `libros()` del barredor y la añade a
   `fondo.jsonl`. Sigue desde el byte donde se quedó (`importado.json`), así que se puede lanzar cuantas veces se
   quiera mientras el barrido escribe. El árbol de departamentos va a `arbol-barrido.json` y se publica junto al del
   barredor (`amazon-categorias.json`).
2. **Carriles diarios fondo → listado** (`carriles_fondo`, al publicar, una vez al día):
   - *presente y futuro*: todo lo que el catálogo no tiene con fecha desde hoy − 60 días (la ventana de la carga);
   - *pasado*: 1.000 libros al día, del más reciente al más viejo (los sin fecha al final), marcados `pasado`; un
     cursor baja cada día y al acabar el fondo empieza otra vuelta. Duran 7 días en el listado.
3. **Rama `catalogo-estado`:** la copia de `amazon-listados.json` solo lleva `fecha`, `visto` y `pasado` (lo único
   que lee la carga), una fila por línea. La copia local sigue entera para `amazon_listados_aplicar`.
4. **Carga nocturna** (`catalogo_amazon.semillas_amazon_listados`): la ventana entra como siempre; lo marcado
   `pasado` entra aunque quede fuera de ella, y `seed_order` lo pone detrás de lo cercano a hoy.
5. **Tope de Amazon:** 75 páginas por listado (no 400); el trozo que llega a la 75 se parte en sus hijos.
6. **Contrato de campos:** `CAMPOS_TARJETA` (lo que devuelve el extractor) y `CAMPOS_FILA` (quién usa cada campo
   de la fila, qué fase lo tiene pendiente o por qué se descarta) en `scripts/amazon_listados.py`.
   `tests/test_amazon_barrido_carga.py` falla si el extractor o `libros()` traen un campo sin clasificar, o si el
   consumidor que se cita no lo lee. Pendientes hoy: `titulo` y `otras_ediciones` (fichas), `autores` (páginas de
   autor). `insignia*` ya se usa (nº 1 del departamento, ver §8.0). Descartados: `opciones` y `edicion`.

## 2. Listado de búsqueda (`/s`, una página = ~16 libros)

| Campo | Dónde | Estado | Para qué / qué ahorra | Prio | David |
|---|---|---|---|---|---|
| ASIN de la tarjeta | `data-asin` | ✅ | identifica la edición sin abrir la ficha | — | [ ] |
| ISBN | ASIN de 10 dígitos → ISBN-13 | ✅ | cruce con el catálogo y altas nuevas | — | [ ] |
| Título | `h2` | ✅ | alta del libro; detecta «edición especial» | — | [ ] |
| Autores con su `/e/ID` | `a[href*="/e/"]` | ✅ guardado | página de autor (foto, bio) sin buscarla | alta | [ ] |
| Fecha de publicación | texto «21 de diciembre de 2026» | ✅ | orden por cercanía a hoy | — | [ ] |
| Formatos con ASIN, precio y PVP | enlaces `/dp/` de la tarjeta | ✅ guardado | precios de los 4 formatos sin abrir fichas | — | [ ] |
| Valoración (estrellas) | `aria-label "4,7 de 5"` | ✅ guardado | línea de estrellas en la tarjeta | media | [ ] |
| Nº de opiniones | «(3.899)», «(1,2 mil)» | ✅ guardado | junto a las estrellas | media | [ ] |
| Insignia «Más vendido» | `.rio-badge-label` + clase `rio-badge-style-BEST_SELLER` | 🟡 guardado, sin mostrar | distintivo con nuestros colores | alta | [ ] |
| Categoría de la insignia | `.rio-badge-supplementary-text` (oculto) | 🟡 | «Más vendido en Misterio» | alta | [ ] |
| «Opciones: N formatos» | texto | 🟡 | saber que hay más formatos de los que se ven | baja | [ ] |
| Edición especial / ilustrada / bolsillo | título | 🟡 | etiqueta en la tarjeta | media | [ ] |
| Imagen de portada | `img.s-image` (id de imagen) | 🟡 | portada real cuando la nuestra es provisional | alta | [ ] |
| Departamentos del panel | `#departments` | ✅ | partir trozos de >400 páginas; mapa a nuestras categorías | alta | [ ] |
| Patrocinado | etiqueta | ✅ (se descarta) | no rompe el orden por fecha | — | [ ] |

Nota: la insignia «Más vendido» solo aparece en el orden por relevancia (`/s?k=libros&i=stripbooks`), no en el orden
por fecha. Para tenerla hay que añadir una pasada por relevancia por departamento (§8).

## 3. Ficha de producto (`/dp/ASIN`), lo que se ve

| Campo | Bloque de la página | Estado | Para qué / qué ahorra | Prio | David |
|---|---|---|---|---|---|
| Sinopsis | `bookDescription_feature_div` | ✅ (arreglada el 21/12, ver §7) | ficha del libro; las altas de Amazon llegan sin ella | — | [ ] |
| Formatos y precios (twister) | `#tmmSwatches`, `#inline-twister-row-media_format` | ✅ | botón de compra al formato que se vende | — | [ ] |
| «1 opción a partir de…» | twister | ✅ (23/12) | `disponibilidad_formatos` → `libro.formatos_solo_terceros`; esos formatos no se enlazan (`purchase_formats`); su precio (de un tercero) no entra. El aviso visible: diseño, con David | alta | [ ] |
| Disponibilidad | `#availability` («En stock», «otros vendedores») y aviso de cada formato del twister | 🟡 (23/12) | estado por formato (`amazon`/`terceros`/`agotado`/`preventa`) en el registro; agotado aún no retira el enlace | alta | [ ] |
| Fecha de entrega | `deliveryBlock` | ❌ | «llega mañana» en la ficha | baja | [ ] |
| PVP («Precio recomendado») | precio tachado | ✅ (si el catálogo no lo tiene) | ahorro en % | — | [ ] |
| Valoración media y nº | `averageCustomerReviews` | ✅ (fichero de valoraciones) | estrellas | — | [ ] |
| Histograma 5★…1★ | `#histogramTable` (carga diferida) | 🟡 (23/12, se lee si está pintado) | `histograma` en el registro; pintarlo: diseño, con David | baja | [ ] |
| Autores **con su papel** | `bylineInfo_feature_div` | ✅ (27 % con traductor; ilustrador y narrador, si los hay) | «traducción de…», «ilustraciones de…» | alta | [ ] |
| Saga y número | `seriesBulletWidget` («Libro 5 de 5») | ✅ | `saga_amazon` → «Orden de lectura» de la ficha, JSON-LD y evidencia de textos | alta | [x] |
| Saga completa en orden | `aplus_feature_div` (A+) | ❌ | todos los tomos con su ASIN | media | [ ] |
| Más vendidos (puesto y categoría) | detalles «Clasificación» | ✅ (75 %) | «n.º 3 en Fantasía juvenil» | media | [ ] |
| Insignia n.º 1 | `zeitgeistBadge_feature_div` | ❌ | «El n.º 1 más vendido en…» | media | [ ] |
| Migas (ruta de categorías) | `wayfinding-breadcrumbs_feature_div` | ✅ | sin listados, la ruta entra en `categorias_amazon` (taxonomía y prompt) | alta | [x] |
| Edad recomendada | detalles | ✅ (si falta) | filtro por edades | — | [ ] |
| Páginas | detalles | ✅ | rellena `numero_paginas` si falta | media | [x] |
| Editorial | detalles | 🟡 | contraste con la nuestra | baja | [ ] |
| Fecha de publicación | detalles | 🟡 | corrige fechas de preventa | media | [ ] |
| Idioma | detalles | ✅ | descarta ediciones no castellanas | media | [ ] |
| ISBN-10 / ISBN-13 | detalles | ✅ | verificación cruzada | baja | [ ] |
| Peso y dimensiones | detalles | ✅ (peso 97 %, medidas 84 %) | datos SEO del libro | baja | [ ] |
| Edición (número) | detalles | ❌ | distinguir reediciones | baja | [ ] |
| Biografía del autor (castellano) | `editorialReviews_feature_div` | ❌ | página de autor con texto propio | alta | [ ] |
| Tarjeta del autor (foto, bio) | `moreAboutTheAuthorCard_feature_div` | ❌ | foto del autor | alta | [ ] |
| Segunda mano «desde» | `olpLinkWidget_feature_div` | 🟡 (23/12) | `segunda_mano_centimos` en el registro; pintarlo: diseño, con David | baja | [ ] |
| Comprados juntos habitualmente | carrusel (6 ASIN en el HTML) | ✅ | relacionados reales | media | [ ] |
| También vieron / compraron | carrusel diferido (`encryptedLazyLoadRenderRequest`) | ✅ (17 % / 7 %) | relacionados; pide cargar el bloque | media | [ ] |
| Portada grande | `data-old-hires` (SL1500) | ✅ | sustituye la provisional | — | [ ] |
| Galería (contraportada, interior) | `colorImages` / `hiRes`, `data-a-dynamic-image` | ❌ | carrusel de portadas | alta | [ ] |

## 4. Ficha de producto, lo escondido (F12)

| Dato | Dónde | Estado | Para qué | David |
|---|---|---|---|---|
| Todas las imágenes en alta | JSON `colorImages` / `hiRes` en un `<script>` | ❌ | carrusel de portadas por formato | [ ] |
| Formatos ordenados con su caption | estado `twister-bo-swatch-captions-data` | ❌ | texto exacto de cada formato | [ ] |
| Orden y filtros del twister | estado `desktop-twister-sort-filter-data` | ❌ | ASIN de todas las variantes | [ ] |
| Estado de compra rápida | `turbo-checkout-page-state` | ❌ | no aporta a la web | [ ] |
| Categoría de la insignia | texto oculto junto a la insignia | ✅ en listados | «Más vendido en…» | [ ] |

## 5. Página de autor (`/e/ID`) y más vendidos

| Dato | Dónde | Estado | Para qué | Prio | David |
|---|---|---|---|---|---|
| ID de autor | enlace de la tarjeta | ✅ | llegar a su página | — | [ ] |
| Foto | `/e/ID` (`og:image`) | ✅ | `enrich-author-photos.py` → foto de la ficha de autor | alta | [ ] |
| Biografía completa | `/e/ID` (a veces en inglés); si no hay, la de la ficha del libro | 🟡 en datos | `amazon_biografia` + `amazon_biografia_origen` del autor (no se pinta: material para la IA, ADR 0011) | alta | [ ] |
| Libro más popular | tile `mostPopularBook` (orden de Amazon) | 🟡 en datos | `amazon_libro_popular` (id del catálogo); pintarlo: diseño, con David | media | [ ] |
| Todos sus libros | `/e/ID` | 🟡 en datos | `amazon_libros` (ids del catálogo, máx. 60) y `amazon_total_libros`; los que faltan van a la carga (`semillas_amazon_autores`) | media | [ ] |
| Más vendidos por categoría | `/gp/bestsellers/books/NODO` | ❌ | insignia y orden por ventas | media | [ ] |

## 6. API de Creators (cuando haya acceso)

Precios, formatos, imágenes y clasificación por ASIN en lote. No da sinopsis. Mientras tanto, todo sale del Edge
lector. Lo que dé la API se cruzará con lo de esta tabla; no sustituye a las fichas.

## 7. Lo que estaba mal y se ha arreglado (autocrítica)

- **Sinopsis basura (21/12):** 15 de los 28 registros de fichas tenían como «sinopsis» el carrusel de detalles
  («Informar de un problema con este producto · Diapositiva anterior…»). Pasaba cuando la ficha no tiene
  descripción: el lector seguía leyendo hasta el siguiente cierre y se tragaba lo de después. No llegó a la web.
  Arreglo: el bloque se corta en el cierre de su propio elemento; lo leído con el lector viejo se vuelve a leer y
  nunca se aplica (`SINOPSIS_V`). El script de cobertura avisa si vuelve a aparecer.
- **«Comprar en Amazon» a tapa dura no disponible (21/12):** el botón iba al formato de la edición aunque Amazon no
  lo venda (solo terceros, sin precio). Ahora, en libros ya publicados, va a un formato con precio.

## 8. Lo que falta, en orden

### 8.0 Ficha completa: hecho el 22/12 (cada campo con su destino)

`page_ficha` devuelve ya todo lo que el Edge lee de la ficha y `CAMPOS_FICHA` dice dónde acaba cada clave; un test
(`tests/test_amazon_ficha_completa.py`) falla si aparece una clave sin destino. Lo que Amazon estrene (carrusel o fila
de detalles que no conocemos) se guarda en `campos_nuevos` del registro para verlo, en vez de perderse.

| Leído en la ficha | Destino |
|---|---|
| puestos en más vendidos | `mas_vendidos_amazon` del libro (se refresca en cada lectura) → fila «Más vendidos en Amazon» de la ficha web (3 mejores sin «Libros», con fecha) |
| insignia «Más vendido» de la tarjeta del listado (`insignia_tipo` BEST_SELLER + `insignia_en`) | nº 1 en ese departamento dentro de `mas_vendidos_amazon` (amazon_listados_aplicar.mas_vendido, con la fecha en que se vio) → misma fila de la ficha e insignia «Más vendido» de la tarjeta si tiene ≤ 9 días; «Oferta flash»/«Finaliza en» no se guardan |
| traductores / otros papeles (ilustrador, prólogo…) | `traductores` / `otros_papeles` (solo si faltan) → filas «Traducción» y por papel |
| dimensiones, peso | `dimensiones_cm` / `peso_g`, solo si el ISBN de la ficha es el del libro → filas «Medidas» y «Peso» |
| «también compraron» / «también vieron» (+ relacionados) | ASIN → id del catálogo (`indice_asin`), máx. 12 → «Libros relacionados» los pone delante (3 como mucho, sin otras ediciones de la misma obra) |
| serie sin número | `saga_amazon {nombre}` si no hay saga → «forma parte de la serie…» (JSON-LD sin `position`) |
| fecha (fila propia o paréntesis tras la editorial) | `fecha_publicacion` si falta, o si Amazon mueve el lanzamiento de la misma edición (mismo ISBN, reciente o por salir, hasta 6 meses de cambio) |
| autores con ID `/e/`, bio de la tarjeta y de la editorial | `amazon_autor_id` en `reading-authors.json` (solo nombre exacto del libro) y almacén de autores (`ficha`), que pone el ID en la cola del lector de páginas de autor. Las bios no se copian (ADR 0011): son material para que la IA escriba la ficha |
| más vendidos de la categoría, preventa, idioma | registro (no se publican): la preventa marca la ficha para releerla al salir |

Todos los campos nuevos pasan por `campos_invalidos` en la validación del catálogo: uno mal formado pone el libro en
cuarentena, no tumba la carga.

Cada punto está también en `.ci/pendientes/formatos-precios/` con su prioridad. Hechos en 8.0: 4 (papeles; falta la
página de autor), 6 (serie sin número), 7 y parte del 10 (idioma, peso, dimensiones).

1. ~~Mostrar la insignia «Más vendido en…»~~ (hecho: insignia de la tarjeta y fila de la ficha) y la línea de estrellas.
2. Disponibilidad por formato («solo terceros», agotado) para que el botón nunca mande a lo que no se vende.
3. Galería de imágenes por formato → **mini carrusel con flechas** en cada portada; con el filtro Kindle o
   audiolibro, la portada de ese formato. (Visual: te lo enseño antes de publicarlo.)
4. Autores con su papel (traductor, ilustrador) y página de autor con foto y biografía propia.
5. Migas y departamentos → mapa a nuestras categorías y géneros.
6. Sagas en orden (serie + A+).
7. Relacionados: «comprados juntos» y «también vieron».
8. Pasada por relevancia por departamento (para la insignia). La pasada por el fondo de catálogo ya corre (§1.5).
9. Botón «Añadir a la cesta de Amazon» (formulario de cesta de Afiliados: `gp/aws/cart/add.html` con ASIN y tag).
10. Idioma, peso, dimensiones, ISBN-10, histograma, segunda mano.

## 9. Cobertura medida

<!-- cobertura:inicio -->
Medido el 2027-01-01 con `python scripts/amazon_campos_cobertura.py --doc` sobre `wt-amazon-edge-lector`.

**Fichas /dp/ (auditoría)**: 4053 registros.

| campo | registros | % |
|---|---:|---:|
| `estado` | 4053 | 100 |
| `fecha` | 4053 | 100 |
| `portada` | 4053 | 100 |
| `asin` | 4029 | 99 |
| `amazon` | 4018 | 99 |
| `precios_v` | 4018 | 99 |
| `sinopsis_v` | 4018 | 99 |
| `ficha` | 4015 | 99 |
| `ficha.editorial` | 4005 | 99 |
| `ficha.fecha_publicacion` | 4005 | 99 |
| `mostrados` | 3984 | 98 |
| `ficha.migas` | 3981 | 98 |
| `ficha.paginas` | 3963 | 98 |
| `ficha.precios` | 3875 | 96 |
| `ficha.idioma` | 3687 | 91 |
| `ficha.isbn13` | 3684 | 91 |
| `ficha.autores_amazon` | 3601 | 89 |
| `ficha.peso_g` | 3574 | 88 |
| `sinopsis_amazon` | 3414 | 84 |
| `portada_amazon` | 3405 | 84 |
| `ficha_v` | 2923 | 72 |
| `ficha.dimensiones_cm` | 2868 | 71 |
| `ficha.mas_vendidos` | 2334 | 58 |
| `ficha.disponibilidad_formatos` | 1636 | 40 |
| `ficha.pvp_centimos` | 1615 | 40 |
| `valoracion` | 1600 | 39 |
| `valoracion.numero_valoraciones` | 1600 | 39 |
| `valoracion.puntuacion` | 1600 | 39 |
| `portadas_formato` | 1351 | 33 |
| `ficha.histograma` | 1302 | 32 |
| `ficha.en_suscripcion` | 1291 | 32 |
| `ficha.tambien_vieron` | 1139 | 28 |
| `ficha.segunda_mano_centimos` | 923 | 23 |
| `ficha.edad` | 806 | 20 |
| `ficha.comprados_juntos` | 727 | 18 |
| `ficha.traductores` | 708 | 17 |
| `faltan` | 706 | 17 |
| `ficha.relacionados` | 677 | 17 |
| `ficha.otros_idiomas` | 667 | 16 |
| `ficha.duracion_min` | 529 | 13 |
| `ficha.narradores` | 528 | 13 |
| `ficha.preventa` | 525 | 13 |
| `ficha.otros_papeles` | 484 | 12 |
| `ficha.saga` | 415 | 10 |
| `sin_confirmar` | 261 | 6 |
| `ficha.campos_nuevos` | 235 | 6 |
| `ficha.ilustradores` | 220 | 5 |
| `ficha.serie` | 200 | 5 |
| `ficha.del_autor` | 166 | 4 |
| `ficha.bolsillo` | 153 | 4 |
| `ficha.tambien_compraron` | 12 | 0 |
| `titulo_amazon` | 1 | 0 |

**Listados /s (barredor)**: 23857 registros.

| campo | registros | % |
|---|---:|---:|
| `asin` | 23857 | 100 |
| `imagen` | 23857 | 100 |
| `titulo` | 23857 | 100 |
| `visto` | 23857 | 100 |
| `fecha` | 23755 | 100 |
| `nodos` | 22926 | 96 |
| `formato` | 22696 | 95 |
| `precio_centimos` | 20732 | 87 |
| `autores` | 19989 | 84 |
| `formatos` | 10879 | 46 |
| `pasado` | 9956 | 42 |
| `opiniones` | 5603 | 23 |
| `valoracion` | 5603 | 23 |
| `pvp_centimos` | 5448 | 23 |
| `edad` | 2913 | 12 |
| `otras_ediciones` | 1570 | 7 |
| `segunda_mano_centimos` | 805 | 3 |
| `edicion` | 191 | 1 |
| `insignia` | 129 | 1 |
| `insignia_en` | 78 | 0 |
| `insignia_tipo` | 78 | 0 |
<!-- cobertura:fin -->
