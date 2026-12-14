# samuel33 · carga nocturna y autores (2026-12-14)

## Hecho
- **Carga**: el run manual 49287482587 sigue **en cola** (no ha arrancado; no se ha comprobado que publique). La PR de datos #2253 (994 libros) está abierta, **CONFLICTING/DIRTY** y no se fusionó: el run 49194337627 la dejó abierta porque `recommendations-browser-qa` falló en ella (20 de 160 consultas sin paridad en `catalogue-filter-parity.mjs` y `guia-web-browser` en `/recomendaciones/editoriales/`, un paso «Encuentra un sello» de más). Es fallo de **código/QA** de la rama de datos atrasada respecto a main (filtros y editoriales están en manos de otros trabajadores): no reproducido localmente (la descarga de la rama falló) y no tocado. El run 49211863641 cedió el turno («lo aplazado entra la noche siguiente»).
- **Fallos de datos reales de esa carga, reparados en origen** (PR de esta rama):
  - «título repetido» (6 libros: guías «Cuerpo de Profesores…», «Neurocomunicación…», «Libros de Cámara…»): `book_title` solo comparaba hermanos con la lista de firmas idéntica; con «primer autor y otros» listas distintas daban el mismo título. Ahora compara por primer autor (`same_lead_books`); el test del catálogo agrupa igual. Reproducido con 3 libros sintéticos antes y después.
  - «precio sospechoso» (10 ebooks a 99 cts en cuarentena): el umbral del contrato (100) era el error, 0,99 € es el mínimo real. Umbral único `reparar_en_origen.PRECIO_MINIMO_CENTIMOS = 99`, que el contrato importa; por debajo se quita el precio, no el libro (regla `precio_sospechoso`).
  - Contrato `test_titulo_dos_puntos` llegó sin clasificar y ponía roja `test_todo_contrato_esta_clasificado`: regla `espacio_dos_puntos` (misma `clean_title` que detecta y repara).
- `scripts/resumen_carga.py` (10 líneas: run, libros nuevos, cuarentena de la carga y acumulada por motivo, reparados en origen, PR y estado, fallo de datos o de código) y `--autores` (cifras). Probado contra el run 49194337627.
- **Orden de carga** verificado en código (`autores_de_novedades` → `semillas_autores` con `first`; `priorizar` por escalones; autores nuevos desde altas de Amazon vía Creators API, `n-<clave>`). Sin Open Library en la carga: test nuevo que lo vigila (`tests/test_resumen_carga.py`).
- **Autores**: fotos (`enrich-author-photos.py`) y Wikidata ya corren dentro de `refresh-reading-catalogue.py` (líneas ~793-795, con plazo): no hacía falta tocar nada. Cifras en main: **3780 fichas · 505 con foto libre (13 %) · 3780 con descripción · 965 con texto propio (biografía, 26 %)**; 510 autores pendientes de probar foto por Wikipedia (`--contar`).

## Comprobado
`pytest tests/test_lecciones.py test_reparar_en_origen test_resumen_carga test_market_published_offer_chronology test_catalogo_amazon test_reading_intake_pipeline`: 161 pasadas. La CI de la PR: ver enlace en el resumen final.

## Fallos y su control (config/lecciones.json)
`titulo-repetido-y-otros-entre-firmas-distintas`, `umbral-de-precio-del-contrato-igual-al-minimo-real`, `contrato-nuevo-sin-regla-de-origen`.

## Pendiente
- **Punto 2 (nodos_sin_mapear) NO hecho**: el artefacto `reading-intake-review` de los runs 49184414269/49194337627 solo trae `carga-…-descargar.json`, `publisher-report.json` y `pr-body.md` (esas cargas no pasaron por la fase transformar con fallos); no hay nodos que mapear y no se inventan. Cuando un run traiga `carga-*-transformar.json`, mapear sus `nodos_sin_mapear` en `AMAZON_SUBJECTS`.
- Run 49287482587 en cola: al arrancar, `python scripts/resumen_carga.py`. Si la PR de datos vuelve a fallar en `catalogue-filter-parity`/`guia-web-browser`, es del trabajo de filtros/editoriales, no de datos.
- Bios propias: 2815 autores sin texto propio (se generan con `reading-author-texts.py`, fuera de la carga: la carga no usa LLM).

## Prompt para seguir
«Lee .ci/samuel33-carga-autores-2026-12-14.md. Ejecuta python scripts/resumen_carga.py; si el run 49287482587 ya acabó y trae carga-*-transformar.json, mapea sus nodos_sin_mapear en AMAZON_SUBJECTS con test. Una tarea, PR con auto-merge.»
