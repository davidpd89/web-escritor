# Datos de editorial: traductor e ilustrador con fuente (D4 tarea 8, solo datos y JSON-LD) — 23/12/2026

Rama `feat/datos-editorial-isbn`. Lo que se ve en la ficha NO cambia (David decide el diseño). Los procesos de fichas siguen desactivados: no se ha reactivado nada.

## Cambios
- `scripts/campos_ficha_amazon.py`: campos nuevos `traductores_fuente`, `ilustradores` e `ilustradores_fuente` (`{origen, url, fecha}`; origen admitido: `amazon_ficha_firma`). Validación de forma: una fuente sin su lista, o una fuente con origen desconocido, URL que no es https o sin fecha, aparta el libro (cuarentena de siempre). Funciones `personas_con_fuente` y `personas_jsonld`: solo con fuente válida, sin nombres vacíos, sin repetidos y sin el nombre de un autor del libro.
- `scripts/reading_amazon_market.py` (`ficha_personas`): `ilustradores` = nombres con el papel «(Ilustrador…)» escrito en la firma (#bylineInfo). No se deduce nada: un nombre sin papel o con otro papel no entra. Siguen también en `otros_papeles`, así que la ficha visible no cambia.
- `scripts/reading-amazon-audit.py` (`apply_ficha_completa`): al poner `traductores`/`ilustradores` guarda la fuente (`https://www.amazon.es/dp/<ASIN leído>` y la fecha de lectura). No pisa un dato que ya existe; si el dato es igual al de la ficha y le falta la fuente, se la añade.
- `scripts/build-reading-catalogue.py`: el Book de la ficha lleva `translator`/`illustrator` (Person) solo con fuente (`**personas_jsonld(b)`). `award` queda fuera.
- Contrato `tests/test-published-jsonld-integrity.py`: en cada Book publicado con `translator`/`illustrator`, cada valor tiene que ser un Person con nombre, no puede estar vacío ni llevar el nombre del autor, y el catálogo lo guarda con `<campo>_fuente`. Los casos sintéticos van en `PersonasConFuente`.
- `tests/test_amazon_ficha_completa.py`: 5 casos sintéticos (fuente guardada, nada deducido sin papel, no se pisa un dato, JSON-LD solo con fuente y sin el autor, firma del builder).

## Fuente: lo que se ha encontrado
- Las tarjetas de los listados `/s` (`amazon_listados_extraer.js`, `.local/amazon-barrido/tarjetas.jsonl`, 0,99 GB) **no traen papeles**: solo nombres con su /e/ID. «Traductor» solo aparece dentro de algún título. Por eso no sirven como fuente.
- Los papeles se leen en la **firma de la ficha de producto** (`amazon_edge_extraer.js` → `ficha_personas`). Es la fuente que se usa aquí.
- La API de Amazon (Creators) también trae `contributors` con `roleType: translator/illustrator`, pero con el nombre en forma «Apellido, Nombre» y sin guardar por libro. Queda como segunda fuente pendiente (habría que reordenar el nombre sin inventar).
- Título original: ninguna fuente actual lo trae. No se ha añadido nada.

## Recuento (catálogo actual, `data/reading-catalogue.json`)
- 28 274 libros (28 156 publicados): **0** con traductor con fuente, **0** con ilustrador con fuente, 0 con traductor sin fuente, 0 con `otros_papeles` y 0 con título original.
- `data/reading-amazon-audit.json` (4945 registros) no publica la `ficha`, y este equipo no tiene `.local/reading-amazon-audit/audit.json`. Los datos llegarán cuando se vuelvan a leer fichas (proceso hoy desactivado).

## Verificaciones
- Comprobado en local: 263 tests en verde (test_amazon_ficha_completa, test-published-jsonld-integrity salvo las páginas, test_reading_amazon_market, test_catalogo_amazon, test_book_saga_jsonld y los 4 de «antes de cada push»), además de test_reading_works (9).
- `test_jsonld_on_published_pages` y `test_published_book_jsonld_identity_parity` necesitan el sitio construido: en local fallan igual en origin/main (falta `sitemap.xml` y las fichas generadas). Los cubre Actions.
- `puerta_previa.py`: elige 286 contratos (más de 50), así que no se ha corrido en local y la cubre Actions. `test_reading_sheet_import_smoke` pasó de 300 s en local.

## Pendiente
- CI de la PR (sin esperar, como pide la norma).
- Segunda fuente: contributors de la API con `roleType`, normalizando el nombre.
- Lector de fichas de editorial (título original, premios, enlace al fragmento). `award` en otra tarea.
- La parte visible, cuando David decida el diseño.
