# samuel33 · carga nocturna y autores (2026-12-14)

## Hecho
- **Carga (reanudación 14/12 tarde)**: el run manual 49287482587 acabó en fallo sin libros nuevos; el 49306223561 (3 h 34) transformó los 994 libros y las comprobaciones de datos pasaron (225+1165 contratos, 27 del artefacto), pero **no publicó**: `ReglaRota: Cambios fuera de los artefactos permitidos: ['data/reading-reglas-por-reparar.json']`. Es fallo de **código** (el registro de reglas por reparar, creado por #2263, no estaba en la lista de rutas publicables), no de datos. Lo arregla la PR #2273 (otro trabajador, auto-merge activo): no la duplico. Los runs programados 49303786062 y 49334186564 salieron verdes sin libros nuevos. La PR de datos #2253 sigue abierta/DIRTY (rama atrasada); tras fusionar #2273 hay que relanzar la carga (los 994 siguen pendientes).
- **Fallos de datos reales de esa carga, reparados en origen** (PR de esta rama):
  - «título repetido» (6 libros: guías «Cuerpo de Profesores…», «Neurocomunicación…», «Libros de Cámara…»): `book_title` solo comparaba hermanos con la lista de firmas idéntica; con «primer autor y otros» listas distintas daban el mismo título. Ahora compara por primer autor (`same_lead_books`); el test del catálogo agrupa igual. Reproducido con 3 libros sintéticos antes y después.
  - «precio sospechoso» (10 ebooks a 99 cts en cuarentena): el umbral del contrato (100) era el error, 0,99 € es el mínimo real. Umbral único `reparar_en_origen.PRECIO_MINIMO_CENTIMOS = 99`, que el contrato importa; por debajo se quita el precio, no el libro (regla `precio_sospechoso`).
  - Contrato `test_titulo_dos_puntos`: main (#2268) lo clasificó a la vez con la regla `dos_puntos`; al fusionar descarté mi duplicado `espacio_dos_puntos`.
  - CI de la PR roja por 2 controles de clase: `resumen_carga.py` listaba con `-L` en vez de `gh_listas.ultimas` y mi test de títulos no estaba en `CODIGO` de la cobertura de contratos. Corregidos.
- `scripts/resumen_carga.py` (10 líneas: run, libros nuevos, cuarentena de la carga y acumulada por motivo, reparados en origen, PR y estado, fallo de datos o de código) y `--autores` (cifras). Probado contra el run 49194337627.
- **Orden de carga** verificado en código (`autores_de_novedades` → `semillas_autores` con `first`; `priorizar` por escalones; autores nuevos desde altas de Amazon vía Creators API, `n-<clave>`). Sin Open Library en la carga: test nuevo que lo vigila (`tests/test_resumen_carga.py`).
- **Autores**: fotos (`enrich-author-photos.py`) y Wikidata ya corren dentro de `refresh-reading-catalogue.py` (líneas ~793-795, con plazo): no hacía falta tocar nada. Cifras en main: **3780 fichas · 505 con foto libre (13 %) · 3780 con descripción · 965 con texto propio (biografía, 26 %)**; 510 autores pendientes de probar foto por Wikipedia (`--contar`).

## Comprobado
`pytest tests/test_lecciones.py test_reparar_en_origen test_resumen_carga test_market_published_offer_chronology test_catalogo_amazon test_reading_intake_pipeline`: 161 pasadas. La CI de la PR: ver enlace en el resumen final.

## Fallos y su control (config/lecciones.json)
`titulo-repetido-y-otros-entre-firmas-distintas`, `umbral-de-precio-del-contrato-igual-al-minimo-real`, `contrato-nuevo-sin-regla-de-origen`.

## Pendiente
- **Punto 2 (nodos_sin_mapear) NO hecho**: el artefacto `reading-intake-review` de los runs 49184414269/49194337627 solo trae `carga-…-descargar.json`, `publisher-report.json` y `pr-body.md` (esas cargas no pasaron por la fase transformar con fallos); no hay nodos que mapear y no se inventan. Cuando un run traiga `carga-*-transformar.json`, mapear sus `nodos_sin_mapear` en `AMAZON_SUBJECTS`.
- Tras fusionar #2273: relanzar `reading-catalogue-sync` (workflow_dispatch) y `python scripts/resumen_carga.py`; cerrar #2253 si queda obsoleta.
- Punto 2: revisados los artefactos `reading-intake-review` no caducados de los últimos 25 runs: ninguno trae `carga-*-transformar.json`; `nodos_sin_mapear` solo se rellena con fallos «sin materia mapeada» y esas cargas no tuvieron ninguno. Nada que mapear sin inventar.
- Bios propias: 2815 autores sin texto propio (se generan con `reading-author-texts.py`, fuera de la carga: la carga no usa LLM).

## Prompt para seguir
«Lee .ci/samuel33-carga-autores-2026-12-14.md. Ejecuta python scripts/resumen_carga.py; si el run 49287482587 ya acabó y trae carga-*-transformar.json, mapea sus nodos_sin_mapear en AMAZON_SUBJECTS con test. Una tarea, PR con auto-merge.»
