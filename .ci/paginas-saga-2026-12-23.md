# Páginas de saga con orden de lectura (23/12/2026)

Origen: plan D4 de posicionamiento, tarea 6 (PR #2727, `.ci/posicionamiento-d4-2026-12-23.md` en
`docs/posicionamiento-rondas-gpt`). Rama `feat/paginas-saga`.

## Cambios

- `scripts/build-reading-catalogue.py`:
  - `build_amazon_sagas` / `amazon_sagas`: agrupa las fichas publicadas en castellano por `saga_amazon` (nombre sin
    tildes ni mayúsculas y, dentro, por autoría compartida: dos series homónimas de autores distintos son dos sagas).
    Una entrega por número; sus ediciones van juntas (la tarjeta es la publicada más reciente). Solo las sagas con
    `SAGA_MIN_ENTRIES = 3` o más entregas.
  - `render_saga`: `/recomendaciones/sagas/<slug>/` con la tarjeta de las listas del catálogo (`_book_items` →
    `list_book`) dentro de un `<ol class="catalogue-author-books">` (mismo estilo, `list-style:none`), una nota
    «Libro N de la saga» por entrega (clase `genre-pick-why`, ya existente), los números que faltan («No están en el
    catálogo los libros 3 de esa numeración») y la primera entrega disponible. JSON-LD: `CollectionPage` sobre
    `BookSeries` + `ItemList` (posiciones 1..N, mismo orden que el HTML) + `BreadcrumbList`. Nunca pinta el total de
    Amazon ni dice «completa».
  - Ficha: `saga_link` («Orden de lectura de la saga «X»», con la clase del enlace «Más del autor») en cada edición
    de una entrega; el `isPartOf` BookSeries gana `url` hacia la página cuando la saga viene de Amazon.
  - `render_outputs`: genera las páginas, entrada en `content-registry` (`reading-saga-<slug>`), redirección noindex
    para una saga que baje del mínimo (como los géneros) y lista en el mapa del sitio.
- `scripts/amazon_autores.py`: `sagas_por_isbn` (serie y número de la página de autor por ISBN-13, desde el ASIN y
  los formatos impresos; descarta ISBN con series contradictorias y series sin número).
- `scripts/reading-amazon-audit.py`: `apply_author_sagas` pone esa serie en `saga_amazon` de los libros sin saga
  (la ficha manda, nunca la pisa); `publish()` la lee de `.local/amazon-autores/autores.json`. Solo datos: no
  regenera textos (`reading-texts.py` ya excluye `saga_amazon` de la huella estable).
- `scripts/publish-reading-refresh.py` y `scripts/ci_content_lane.py`: rutas `recomendaciones/sagas/*/index.html`.
- `tests/test_paginas_saga.py` (nuevo, 7 tests sintéticos) y dos entradas en `CODIGO` de
  `tests/test_check_reading_data_cobertura.py` (recorren libros sintéticos, no el catálogo).

## Cifras medidas (datos de main, 23/12)

- **Hoy en main: 0 sagas con página.** Ninguna de las 28.274 fichas tiene `saga_amazon` (el lector de fichas todavía
  no ha publicado ninguna saga).
- Simulación con `amazon-autores.json` de `catalogo-estado` (489 autores leídos, f2617a28f4f) aplicado con el código
  nuevo: 2.262 ISBN con serie y número; 168 fichas ganarían `saga_amazon`; **16 sagas con página**, 71 fichas
  enlazadas. Con huecos de numeración: Diario de Greg (1-3, 7-9, 16, 20, 21), Superpatata, Magic Animals, Carl el
  Mazmorrero (desde el 4), Dragon Quest Dai, Minecraft, Sweet Home. Completas en el catálogo del 1 al último: Harry
  Potter (7), Pandilla Paloma (4), El Talismán, Las Tres Noches, Lightlark, Los misterios de Eversand, Los PATIO,
  Nana y Rokesby (3).
- Las páginas aparecerán cuando la próxima publicación de Amazon (`reading-amazon-audit.py publish`, en el PC de
  David) aplique las series de la página de autor.

## Verificaciones

- `tests/test_paginas_saga.py`: 7 pasan (posiciones sin huecos ni duplicados, ItemList = HTML, <3 entregas sin página
  ni enlace ni sitemap —con `build-sitemap.collect_urls` sobre un árbol temporal—, nunca «completa», enlace desde
  cada edición, serie de autor sin pisar la de la ficha, ruta publicable).
- Pasan: `test_amazon_autores`, `test_reading_amazon_audit`, `test_book_saga_jsonld`, `test_check_reading_data_cobertura`,
  `test_reparar_en_origen`, `test_gh_listas`, `test_git_rutas_nul`, `test_reading_text_publication_retry`,
  `test_toca_catalogo`, `test_worktrees_abandonados`.
- `puerta_previa.py`: 297 contratos afectados (>50): la cubre Actions. `tests/test-ci-content-lane.py` reconstruye el
  sitio entero y pasó de 10 min en local: lo paré (sin procesos colgados) y queda para Actions.

## Pendiente

- Ver en la CI de la PR los contratos del sitio (sitemap, registro, allowlist pública, content lane).
- Diseño: no hay índice de sagas (`/recomendaciones/sagas/`) ni bloque visual nuevo; la ficha usa el enlace con
  estilo «Más del autor». **Para David**: ¿quiere un índice de sagas o un bloque propio de orden de lectura en la
  ficha? Requiere diseño aprobado.
- `seriesTitle` de Amazon a veces no es el nombre editorial de la serie (p. ej. «Neuromante» para la Trilogía de
  Sprawl); se publica tal cual lo da Amazon, sin corregirlo a mano.
- Medida (plan D4): impresiones de consultas con «orden», «saga» o «libro N» a 28 días, cuando haya páginas.
- `.github/workflows/carcasa-publica-qa.yml` ignora `recomendaciones/generos/*`; las páginas de saga no están en esa
  lista (no se tocan workflows en esta tarea). Si dispara ejecuciones de más, añadirlas allí.
