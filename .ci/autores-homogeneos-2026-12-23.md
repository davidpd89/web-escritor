# Autores homogéneos con el catálogo y fotos de Wikidata (23/12/2026)

Rama `feat/autores-homogeneos`, base `origin/main` 6a00095a77d (con #2735, que ya creó `book_card` y `card_grid`).

## 1. Medición previa (antes de programar)

He renderizado en memoria, con datos reales, la ficha de un autor (Neil Gaiman, 3 libros) y la tarjeta de catálogo del
mismo libro. La ficha de autor usaba `list_book` (`ul.catalogue-author-books > li`) y el catálogo usa `book_card`
(`li.catalogue-card[data-card=libro]`). Lo que **faltaba** en la ficha de autor:

| Dato o marcado | Catálogo (`book_card`) | Autor (`list_book`) |
|---|---|---|
| Precio por formato (tapa, Kindle, audio, con descuento) | `catalogue-formats--card` con un precio por formato | un solo botón «Tapa blanda en Amazon», sin precio |
| Prueba Kindle Unlimited / Audible | sí (`is-trial`) | no |
| Valoración | `catalogue-rating-line` | no |
| Géneros | `catalogue-tags--compact` | no |
| Sinopsis | `catalogue-card__description` | no |
| Insignias (más vendido, edición, novedad) | `catalogue-cover-box` con cinta | no |
| Autoría con enlaces | `catalogue-author` | no |
| Editorial y páginas | `catalogue-byline` | sí, en texto plano |
| Fecha | `catalogue-when` | sí, en texto plano |
| Compartir | `catalogue-share` | no |
| Atributos de filtro (`data-genero`, `data-format-prices`…) | sí | no |
| Ediciones | una tarjeta por edición | agrupadas, con una línea «Otras ediciones: …» |
| Orden | fecha desc. y, el mismo día, portada real antes que provisional | fecha desc. y título (sin criterio de portada) |

## 2. Qué cambia

- **Una sola tarjeta**: `render_author` pinta `card_grid` (`book_card`) en «Libros de X» y en «Próximas ediciones».
  Desaparecen `list_book`, `ul.catalogue-author-books` y «Otras ediciones» en la ficha de autor. Es el mismo marcado y
  el mismo CSS que el catálogo y que la ficha de sello. No hay diseño nuevo.
- **Mismo orden**: nueva función `catalogue_order()`. Es la clave que ya usaba `hub_context`, ahora extraída, y la usan
  el catálogo y la ficha de autor.
- **Auditor** (`auditar_fichas_autor.py`): ahora lee `ul.catalogue-grid` y `a.catalogue-card__ficha`, y sigue
  aceptando el marcado anterior.
- **Coste**: `book_card` costaba unos 6 ms por tarjeta (`list_book`, 1,2 ms), y la mitad se iba en limpiar la
  sinopsis (`strip_shouting`). He añadido `_clean_paragraph` con `lru_cache` (es una función pura del texto). En caliente,
  que es como se pintan las fichas de autor tras el catálogo, baja a unos 1,9 ms. Con las ~15.400 tarjetas de autor
  por build, el coste extra pasa de unos 75 s a unos 18 s. Medido en un portátil cargado, así que la cifra es solo
  orientativa.
- **Fotos** (`enrich-reading-authors.py`, el proceso de la carga nocturna que ya rellena `foto` desde P18 y Commons con
  autor, licencia, `licencia_url` y `fuente_url`): `title_keys` añade cada título sin el ruido de edición final
  (`EDITION_NOISE`: «nº 05», «Volumen I», «Edición especial», «2.ª edición», «Estuche», número final) y conserva la
  clave original. `PHOTO_SEARCH` pasa de 2 a 3, así que la automatización vuelve a mirar a los autores sin foto ya
  buscados. Nunca se usan fotos de Amazon. La comprobación de identidad (`same_person`) no se relaja.

## 3. Fotos: medición

Datos de `data/reading-authors.json` en la base: 4.223 autores, 750 con foto y 1.387 con Wikidata.
- 641 autores tienen Wikidata y no tienen foto. Ya buscados con `fotos=2`: 537. Nunca buscados: 104 (pendientes por
  `descripcion`).
- 177 tienen P18, y 168 de ellos con licencia libre y nombre de fichero de retrato.
- De esos 168, pasan ahora `same_person` **19**:
  - 5 ya pasaban: son pendientes que la carga habría resuelto igual.
  - **14 pasan gracias a las claves nuevas** (Goscinny, Tezuka, Isayama, Wittgenstein, William Blake, Khalil Gibran,
    Miguel Hernández, Tillieux, Cauvin…).
  - Todos son la persona correcta, revisados a mano por nombre y descripción.
- **Resultado: +19 fotos esperadas** en las próximas cargas nocturnas (de 750 a unas 769). Necesitan el almacén
  `READING_COVERS_STORE_DIR`, que en local no está, así que no he descargado ninguna.
- **No medido**: la otra fuente de foto (imagen de cabecera de Wikipedia) para los 464 sin P18. Con `PHOTO_SEARCH=3`
  también se reintenta, y puede sumar alguna más.
- Los otros ~149 con P18 libre siguen sin pasar la identidad. Muchos son personas correctas cuyo título en español no
  sale en su Wikipedia (Unamuno, Joyce, Miyazaki), pero **varios son homónimos mal casados**, así que relajar la
  comprobación publicaría caras equivocadas. Casos: Julia Cameron → Q230120, «fotógrafa británica», para «El camino del
  artista»; Daniela Vega → «actriz chilena», para «El oso Teo»; Brad Anderson → «director de cine», para cómics.

## 4. Verificaciones

- Tests nuevos (sintéticos): `tests/test_autores_homogeneos.py`, 8 tests en verde. Comprueban la tarjeta igual a la del
  catálogo y en su orden, que no queda la lista propia, que hay un solo componente, que el auditor lee la rejilla, las
  claves sin ruido, que lo corto no vale, una mención con la clave limpia y que se reintentan los ya buscados.
- Ajustado `tests/test_reading_author_count.py`: el precio ahora sale en la caja de formatos (`<strong>precio`).
- En local, 141 tests en verde de autor, sello, auditor, pagefind, enriquecimiento y fotos, más los 4 obligatorios.
  Fallan 7 de `test_reading_publisher_pages.py` solo por `FileNotFoundError: recomendaciones/index.html` (HTML
  generado que el worktree parcial no tiene; ya pasaba en #2735). Los cubre la CI.
- `puerta_previa.py --lista`: 111 contratos (>50). No se ha corrido en local; la cubre Actions.
- CI de la PR: lanzada, **no comprobada**.

## 5. Consultas a David

1. **Peso de las fichas de autor grandes.** La tarjeta del catálogo pesa unas 3 veces más que la lista: «Varios
   autores» (421 libros) pasa de 719 KB a 2,3 MB, y «Susaeta Ediciones» (170) de 307 a 962 KB. El presupuesto de
   `qa/reading-growth-simulation.py` es 600 KB por página no paginada. La simulación ya estaba roja del 20 al 22/12.
   Lo que encaja con el sello es **paginar la ficha de autor a 48**, como la de sello, pero toca las rutas permitidas
   (`publish-reading-refresh.py`, `ci_content_lane.py`, `refresh-reading-catalogue.py`, cuarentena, discoverability) y
   los filtros de ruta de workflows. Recortar a 48 sin paginar rompería el auditor (`libros-del-autor-sin-enlace`).
   ¿Se pagina en una tarea aparte?
2. **Ediciones agrupadas.** La ficha de autor ya no agrupa ediciones con «Otras ediciones»: una tarjeta por edición,
   como el catálogo. El recuento «N ediciones · M obras» se mantiene. ¿Está bien así?
3. **Wikidata mal casado** en al menos 3 autores (Julia Cameron, Daniela Vega, Brad Anderson): su ficha enlaza
   `sameAs` y fechas de vida de otra persona. No da foto, porque `same_person` lo frena, pero el dato es erróneo.
   Haría falta revisar los QID con descripción de otro oficio (tarea aparte).

## Pendiente

- Que la carga nocturna con almacén aplique las +19 fotos, y comprobar la cifra real en `data/reading-authors.json`.
- CI de la PR.
