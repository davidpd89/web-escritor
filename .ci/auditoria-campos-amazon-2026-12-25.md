# Auditoría de campos de la ficha de Amazon: qué se descarga y qué se pierde (25/12/2026)

Pregunta: ¿qué dato de la ficha de Amazon descargamos y se pierde antes de llegar a la web?

**Respuesta corta:** se perdían dos datos por fallo. **El PVP** se perdía en el extractor: estaba vacío en las 8.598 fichas guardadas, y 3.154 de ellas enseñaban «-5 %». **El histograma** de estrellas se perdía en `ficha_histograma`: se quedaba fuera en 13 de 20 fichas. Los dos están arreglados en la rama `auditoria-campos-amazon`, cada uno con su prueba. La rama **no está empujada** porque main sigue en rojo (ver «Pendiente»). Hay además cuatro datos que se guardan y no se pintan, o que no lee nadie; están anotados y sin tocar.

## Método (lo comprobado)

- **Muestra:** 60 fichas de `C:/GIT/wt-amazon-edge-lector/.local/reading-amazon-audit/completas`, leídas el 25/12, en solo lectura. Se cogieron 10 por clase (audiolibro, manga, infantil, próximo lanzamiento, Kindle y papel) con semilla 20261225, sobre 6.509 fichas leídas hoy.
- **Funciones reales ejecutadas en orden:**
  - `ficha_de` / `page_ficha` y `audit_book` (con un `fetch` que sirve el bloque guardado);
  - `public_record` (lo que publica `data/reading-amazon-audit.json`);
  - `apply_audit`, `apply_synopsis`, `apply_ficha` → `apply_ficha_completa` y `aplicar_categorias`, sobre un libro vacío, para medir lo que puede llegar;
  - `amazon_ficha_item.listo` (el camino de las altas nuevas).
- **Contraste con lo real:** las 24 fichas de la muestra que ya están en `audit-plano.json` (12 con registro completo).
- **data/:** recuento sobre los 29.980 libros publicados de `data/reading-catalogue`.
- **Web:** `render_book` sobre un libro real con marcas únicas en cada campo, buscadas en el texto visible y en el JSON-LD. No se construyó la web; el pico de memoria fue de 596 MB.
- **Resultado:** 54 de las 60 fichas dan `ok`. Las 6 «otra_obra» son un artefacto del libro sintético: el título lleva corchetes y no casa consigo mismo sin ellos. Como no hay HTML, `page_rating`, `page_cover_url` y `page_synopsis` se contrastaron con el registro real y con tres HTML reales que el lector sin navegador deja en `%TEMP%`. Amazon no se abrió.

## Tabla

Las cifras son «X/60» en el bloque. En «guardado» (ficha o registro), sobre las 54 fichas `ok`. En «data/», libros publicados con el campo.

| Campo del bloque | En Amazon | Guardado | En data/ | En la web | Si se pierde: dónde y por qué |
|---|---|---|---|---|---|
| `pvp` («Precio recomendado») | **0/60**, pero 21/60 con `descuento` | 0 | `pvp_centimos` 7.682 (de la API) | sí (precio de referencia) | **FALLO, arreglado.** `amazon_edge_extraer.js` usaba `querySelector` con una lista de selectores, que devuelve el primero del documento: `#corePrice_feature_div`, que no lleva el PVP. El PVP está en `#corePriceDisplay_desktop_feature_div`, más abajo. Con el HTML real de 8466672087 daba `None`; ahora da `20,90`. |
| `histograma` | 20/60 | **7** (ahora 20) | registro publicado | no (a propósito) | **FALLO, arreglado.** Amazon no pinta las filas al 0 %, y `ficha_histograma` exigía las cinco. En el almacén entero, ahora se leen 3.084 de 3.084. |
| `detalles` | 60/60 | edad 21, páginas 43, fecha 54, idioma 54, isbn13 43, medidas 19, peso 31, saga 10, serie 3 | edad 1.019, páginas 29.721, medidas 2.943, peso 4.109, saga 1.004 | sí («Datos/Más datos de la edición», JSON-LD) | Sin pérdida. `editorial` se descarta a propósito: el sello lo fija la ingesta. |
| `mas_vendidos` | 41/60 (36/54) | 36 | 1.777 | sí | Sin pérdida. |
| `migas` | 60 | `categorias_amazon` 54, `publico_amazon` 15 | 14.221 / 2.992 | sí (clasificación) | Sin pérdida. |
| `migas_nodos` | 60 | — | — | — | A propósito: lo usa `amazon_isbn_sueltos`, no este camino. |
| `firma` | 60 | `autores_amazon` 54, traductores 13, otros papeles 12, ilustradores 5 | 380 / 640 / 229 | traductores y otros papeles visibles; ilustradores en el JSON-LD y en la página | Sin pérdida. |
| `autores_tarjeta`, `bio_editorial` | 30, 23 (28, 22 en las `ok`) | id y biografía en `autores_amazon` | `amazon_autor_id` | página de autor | A propósito: la biografía no se publica tal cual (ADR 0011); va al almacén de autores. |
| `carruseles` | 47 | también vieron 14, relacionados 15, también compraron 4, del autor 3, más vendidos en 4 | también vieron 213, también compraron 32 | sí, con el filtro de público y edad | Sin pérdida: solo se enlazan los ASIN que están en el catálogo. `del_autor` y `mas_vendidos_en` se quedan en el registro local como candidatos a alta. |
| `comprados_juntos` | 6 (5/54) | 5 | dentro de `tambien_compraron` | sí | Sin pérdida. |
| `formatos` | 37 | registro `amazon`, precios 21, disponibilidad 9, suscripción 3 | `formatos_compra`, `formatos_en_suscripcion` 509 | sí (botones y filtros) | Sin pérdida. |
| `precio` (caja de compra) | 36 | `precios` | `formatos_compra[].precio_centimos` | sí | Sin pérdida en lo real: 0 registros reales con selector vacío y caja con precio. El 0,5 % (12 de 2.468) abre una ficha cuyo selector no marca el ASIN propio, y ese precio no entra. Se deja así a propósito: enlazarlo pondría el precio en el formato de otra edición. |
| `precios_audible` | 10 | `precios.audiolibro` | `formatos_compra` | sí | Sin pérdida. |
| `disponibilidad` | 36 (32/54) | preventa 19, `disponibilidad_formatos` 9 | `formatos_solo_terceros` 4 | no se enlaza el formato | Sin pérdida. |
| `portada` | 60 | `portada_amazon` y `portadas_formato` 28 | portadas | sí | Sin pérdida. |
| `idiomas_obra` | 17 (14/54) | `otros_idiomas` 14 | 59 | sí (banderas y filtro «Traducido a») | Sin pérdida. En lo real quedan 7 lenguas sin código (bengalí, guyaratí, panyabí…): salen en `campos_nuevos`. |
| `descripcion` / `sinopsis` | 58 / 54 | `sinopsis_amazon` 54 | `sinopsis_completa` 8.175 | sí | Sin pérdida. |
| `valoracion`, `valoraciones` | 20 | `valoracion` (de `page_rating`, sobre el HTML) | `reading-market.json` | sí (nota) | Sin pérdida: los 3 registros reales con nota coinciden con el bloque. |
| `segunda_mano` | 14 | 0 | — | no (a propósito) | A propósito. Además, el texto es «Otros vendedores… Nuevos (7) desde…», no segunda mano, así que `ficha_segunda_mano` hace bien en descartarlo. |
| `opiniones`, `resumen_opiniones` | 18, 8 | — | — | no | A propósito: es material para las reseñas propias y no se publica. |
| `editorial` (textos de la editorial) | 24 | — | — | no | A propósito: material para la IA. |
| `aplus`, `imagenes`, `videos`, `muestra` | 3, 10, 0, 16 | — | — | no | A propósito: pintarlos es decisión de diseño de David. |
| `serie_texto` | 18 | no se lee | — | — | **Sin uso.** En 17 de 18 repite «Libro N de M» / «Parte de» de los detalles, que sí se usan. El que falta es un estuche («Estuches de la serie…»), así que no hay pérdida real. |
| `descuento` | 21 | no se lee | — | — | Sin uso. Ahora queda solo como comprobación del PVP. |
| `numero_uno`, `comprados_mes` | 0, 0 | no se leen | — | — | Sin uso en el código (solo están documentados). No se pueden medir: ninguna ficha de la muestra los trae. |
| `narradores`, `duracion_min` (de la ficha de Audible) | 10 | 10 | 47 / 47 | **no** | **Se guarda y no se pinta.** Pendiente de diseño con David (`campos_ficha_amazon.py`). Solo anotado. |
| `url`, `titulo_pagina`, `titulo`, `captcha`, `no_encontrada` | 60 | control | — | `titulo` sí | — |

### Otras notas, sin arreglo

- **Carruseles de Audible sin destino.** Son «Las personas que compraron esto también compraron» (108 fichas en el almacén) y «…vieron esto también vieron». No casan con `CARRUSELES`. En el camino real no se pierde nada: la auditoría abre la ficha de Audible solo para precio, narrador y duración, y ningún registro real de `audit-plano` los trae.
- **Avisos en `campos_nuevos` de los registros reales.** «Explorar más en la tienda» aparece 203 veces y es genérico. «Medida Lexile» aparece 5 veces y es nivel de lectura; podría servir para la edad, pero hoy no tiene uso.
- **Altas nuevas (`listo`).** `FICHA_VIAJA` no lleva `narradores` ni `duracion_min`. No se pierde nada, porque `page_ficha` de una ficha de papel no los da.

## Cambios (rama `auditoria-campos-amazon`, commit local)

- `scripts/amazon_edge_extraer.js`: el PVP se busca en el texto de todos los contenedores de precio, no solo en el primero. «PVP ed. impresa», que sale en las fichas Kindle, sigue sin contar.
- `scripts/reading_amazon_market.py` (`ficha_histograma`): una fila que falta cuenta como 0 % si lo leído suma alrededor de 100. Si no suma eso, el histograma sigue estando a medias y se descarta.
- Pruebas:
  - `tests/test_amazon_extractor_pvp.py` (nueva): pasa el extractor real con cheerio sobre la estructura de la página real e incluye el caso Kindle.
  - `tests/test_amazon_disponibilidad_formatos.py`: test de filas al 0 % y ajuste del caso «a medias». El de antes, 70 % + 30 %, era justo el caso real que se perdía.

## Verificaciones

- Las pruebas nuevas y las cercanas pasan: 83 de 84 (extractor de PVP, disponibilidad, `edge_ficha`, fichas completas, narrador y fichas planas). El que falla es `test_amazon_edge_ficha::test_run_reads_with_the_edge_reader`, que **ya estaba roto en main**: desempaqueta 7 argumentos de `loop` y #3129 añadió `lotes`.
- Extractor corregido sobre HTML real: 8466672087 → `pvp 20,90`; Kindle B0HP57N8D8 → `None` (correcto).
- No se ha comprobado:
  - el PVP en fichas nuevas guardadas, que no existirán hasta que el lector las relea;
  - el extractor en el Edge real: `querySelectorAll` se comporta igual, pero no lo he ejecutado;
  - `puerta_previa.py`, porque no he empujado.

## Pendiente

- **Main en rojo, así que no he empujado** (norma: si sigue rojo tras rebasar, se apunta y se para). El último run completado de «Contratos en main tras fusionar» es 51833066752 (3b0824570), en failure. Rebasado sobre c10ca5b7d5b, siguen cayendo tres tests ajenos a este cambio:
  - `test_amazon_lector_log_heredado::test_pid_del_lector_queda_apuntado`;
  - `test_carga_recuperada_autores_sellos::test_autores_y_sellos_antes_de_publicar` (falta `amplia=True` en `assemble`);
  - `test_amazon_edge_ficha::test_run_reads_with_the_edge_reader` (`loop` con 8 argumentos).
- Cuando main esté verde: rebasar, pasar la puerta corta y `puerta_previa.py`, empujar y abrir la PR con auto-merge.
- Para David: pintar narradores y duración del audiolibro (47 libros ya los tienen) y decidir si «Medida Lexile» sirve para la edad.

PR: sin abrir (main rojo). Worktree: `C:/GIT/web-escritor/.worktrees/campos-amazon`.
