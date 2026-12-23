# JSON-LD de ficha: workExample por formato, Offer fiable y saga con posición (H-119, H-120) — 23/12/2026

Rama `fix/jsonld-offers-saga`, base `origin/main` e34cd908. Sin cambios visuales (solo el `application/ld+json`).

## Punto de partida (origin/main, no el checkout viejo que citaba Copilot)
- El Book de la ficha ya tenía `offers` (precio del botón principal, `main_offer`: comprobado ≤ `OFFER_MAX_DAYS`=3 días) pero **sin `availability`**.
- `workExample` solo existía dentro de `exampleOfWork` (otras ediciones con ficha propia, `edition_example`); **ningún nodo por formato** de la propia ficha (tapa blanda, Kindle, audiolibro…).
- H-120: p52 (#2638) ya ponía `isPartOf` BookSeries + `position` con la **saga de Amazon** (`saga_amazon.numero`). Faltaba `position` en la **saga del texto propio del autor** (solo iba en el ItemList `#orden-saga`). No se repite lo de p52; se mueve a `saga_schema()` sin cambiar su salida.

## Cambios (`scripts/build-reading-catalogue.py`)
- `offer_schema(o, b, anchor)`: Offer con `price`, `priceCurrency` EUR, `availability` (InStock / PreOrder si la fecha de publicación es futura) y `url` de Amazon (con `language=es_ES`, la misma de la casilla). Solo si hay `precio_centimos`, `offer_is_current` (≤ 3 días, mismo criterio que el botón y la caja de formatos) y la URL lleva `tag=` de afiliado. Si no, no hay Offer.
- `format_examples(b, anchor)`: `workExample` con un Book por formato de `purchase_formats` (los que la caja enlaza): `bookFormat`, `isbn` solo en el formato de la propia edición, `offers` si `offer_schema` lo da. Sin `@id` ni `name` (no chocan con `check-canonical-entity-ids.py`). Con un solo formato no se añade (repetiría el Book).
- Offer principal del Book: añade `availability`.
- `saga_schema()`: saga propia → `isPartOf` + `position` (orden de lectura, 1-based, `saga_position`); saga de Amazon → igual que p52.
- Test nuevo `tests/test_book_jsonld_formatos_saga.py`: fichas sintéticas con precio, sin precio fiable (sin precio / precio de hace 19 días / URL sin tag), un solo formato, preventa, saga propia, saga de Amazon con y sin número y sin saga; todos los bloques ld+json se parsean con `json.loads`.

## Documentación consultada (Google Search Central, leída el 23/12/2026; ninguna muestra fecha de actualización)
- Book: https://developers.google.com/search/docs/appearance/structured-data/book — Book actions «limited to book providers with a wide selection of available books» (requiere alta como proveedor, así que esto no da resultado enriquecido por sí solo). Edición en `workExample`: `bookFormat` (AudiobookFormat, EBook, Hardcover, Paperback), `isbn` (ISBN-13), `inLanguage`, `potentialAction` (ReadAction con `expectsAcceptanceOf` Offer). No se añade `potentialAction`: es el formato de los socios de Book actions y la tarea pide Offer.
- Merchant listing / Offer: https://developers.google.com/search/docs/appearance/structured-data/merchant-listing — `price` (> 0) y `priceCurrency` obligatorios; `availability` y `url` recomendados; `priceValidUntil` en pasado puede ocultar el resultado (no se usa). Google puede verificar precio y disponibilidad contra la página: por eso solo se declara el precio que la caja de formatos muestra como comprobado.

## Verificaciones
- Comprobado en local (copia de `scripts/`, `tests/`, `data/`, `schemas/` de e34cd908 con `git archive`): `tests/test_book_jsonld_formatos_saga.py` 7/7; con `test_book_saga_jsonld.py` y `test_comparador_ediciones.py` (exampleOfWork/workExample de ediciones), 19 pasan. Falla 1, `test_cabecera_blanca_en_la_hoja_de_estilos`, porque falta `assets/reading-catalogue.css` en la copia parcial. No tiene que ver con el cambio.
- Diff del builder frente a e34cd908: 59 líneas, LF, `ast.parse` OK.
- Datos locales (catálogo de noviembre): las 2.769 URLs de `formatos_compra` llevan `tag=davidporto-21`, así que el filtro `tag=` no deja fuera ofertas reales.
- Sin comprobar en local, lo cubre Actions: los 4 tests de la puerta rápida (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`, `test_git_rutas_nul`), que necesitan un repo git y se colgaron 20 min en la copia sin git, y `puerta_previa.py`, que necesita el diff en un worktree.
- Main en verde al empujar: el último run completado de «Contratos en main tras fusionar» es success (bee2b000).
- Incidencia: hoy git va muy lento. `wt.py nuevo` no terminó en 10 min y el worktree `.worktrees/jsonld-offers-saga` quedó a medias. El commit se hizo con plumbing (`hash-object` + índice temporal + `commit-tree`) sobre e34cd908, sin checkout. Ese worktree se puede borrar con `wt.py limpiar`.

## Pendiente
- Comprobación de 5 fichas reales tras el build: la deja a Actions/QA tras despliegue (worktree parcial; git muy lento hoy, el checkout completo no terminó en 10 min). Fichas sugeridas: las dos de H-119/H-120 (`lo-que-somos-bajo-la-piel-…-9788423370511`, `los-ninos-de-bullerbyn-1-9791387686321`) y tres con Kindle/audiolibro.
- H-121 (enlace Amazon por formato junto al precio) no entra: es visual.
