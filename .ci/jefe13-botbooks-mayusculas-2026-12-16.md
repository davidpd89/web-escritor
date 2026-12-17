# jefe13 · bot-books.json y URL con mayúsculas (16/12/2026)

Rama `jefe13/botbooks-mayusculas`. Decisiones del jefe implementadas tal cual; Cloudflare y workflows sin tocar.

## A) Mayúsculas → 404
- **Hoy no funcionaba**: `assets/404-redirect.js` solo rescataba enlaces con el dominio delante. Ahora, si la ruta lleva mayúsculas y la versión en minúsculas existe (HEAD 2xx), redirige conservando query y hash; si no existe se queda en la 404 (sin bucle). Test: `tests/test-404-redirect.mjs`.
- **Contrato** en la puerta que ya recorre enlaces internos (`scripts/check-internal-graph.py`, corre en content-index-check/findability/postdeploy): ERROR `uppercase-path` para href interno, canonical, og:url y `<loc>` de `sitemap*.xml`. Query, fragmento y externos no cuentan. Test: `tests/test_internal_graph_mayusculas.py` (7 casos).
- **Origen**: no hay ninguno que arreglar hoy. Slugs/URL de catálogo (26.213 libros), autores, editoriales y registro (31.605 entradas): 0 con mayúsculas; 3.375 páginas generadas de otro checkout: 0 enlaces/canonical/og:url con mayúsculas. El contrato lo mantiene así.
- **Aceptado**: las URL externas con mayúsculas que acaban en 404 (buscadores, redes) siguen dando 404 para ellos; solo se rescata al lector con JS. Impacto bajo.

## B) bot-books.json
- **Consumidores**: `bots/book-finder.mjs` (buscador), `bots/community-bot-worker.mjs`, tests. Campos usados: id, titulo, autores, sinopsis, categorias, edad_min, fecha, formatos{precio,url}, amazon, web, portada. **No usados**: editorial, anio, edad (texto), paginas.
- **Causa raíz** (no solo el tamaño): `scripts/build-bot-index.py` no lo llamaba nadie (fichero versionado a mano, 1.841 libros = 7 %) y `data/` no está en `PUBLIC_DIR_PREFIXES`: **https://davidportodiaz.com/data/bot-books.json daba 404** (comprobado en vivo). El worker (aún no desplegado) nunca habría tenido índice.
- **Rediseño**: `build-bot-index.py` entra en `materializar_generados.py` (BUILDERS y CHECKS, GENERADOS, `.gitignore`, `ci_content_lane`): se genera en cada carga/CI, no se versiona (`data/bot-books.json` borrado). Salida pública `recomendaciones/bot-books.json` (manifiesto, 5 KB) + `recomendaciones/bot-books/NN.json` (16 trozos por crc32 del id; potencia de 2 según 2.000 libros/trozo). Registro compacto con claves cortas, categorías por posición, URL de compra estándar guardada solo como código, web/amazon-por-ISBN/portada derivados. Lector `bots/book-index.mjs` (expande a la forma que usa el buscador; pide los trozos con `?v=<versión>` y falla si el total no cuadra).
- **`--check`**: falla si lo que hay en disco no es lo que sale del catálogo, si sobran trozos, y si el índice no cubre **exactamente** los publicados (ni falta ni sobra, ids únicos, total del manifiesto).
- `test-book-finder` y `test-community-bot-worker` usan un fixture (`tests/fixtures/bot-index-fixture.mjs`): las expectativas ya no dependen del catálogo vivo; si existe el índice real materializado, además se validan sus 26.125 libros y una búsqueda (<2 s).

| | antes | después |
|---|---|---|
| Libros en el índice | 1.841 de 26.125 (7 %) | 26.125 de 26.125 (100 %) |
| Tamaño | 1,7 MB (25,4 MB si se regeneraba entero) | 11,9 MB en 16 trozos (máx. 0,79 MB) + 5 KB de manifiesto |
| Publicado | no (404) | sí, `recomendaciones/` |
| Búsqueda sobre el real | — | < 2 s (test completo 1,5 s) |

## Comprobado (local)
`tests/test_bot_index.py` (8, incluye lanzar los 3 .mjs), `tests/test_internal_graph_mayusculas.py` (7), `test_lecciones`, `test_corte_generados`, `test_gh_listas`, `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_materializar_generados` (23 de 24), `test-ci-content-lane`: verde. `python scripts/build-bot-index.py --check` OK sobre el catálogo real. Lecciones nuevas en `config/lecciones.json` (2).
## Fallos locales ajenos
Worktree ligero: `test_la_huella_cambia_con_el_dia_de_madrid`, `test_git_rutas_nul` y `test_catalogue_index` necesitan `recomendaciones/magia-con-coste` y las portadas locales (build-reading-catalogue aborta con «portada local inexistente»). Decide CI.
## Pendiente
- CI de la PR (esperar_requeridos).
- Fusionada: el worker de comunidad sigue **sin desplegar** (David, `bots/deploy-community-bot.ps1`); su URL por defecto ya apunta al nuevo índice.
- Comprobar en vivo tras desplegar: `https://davidportodiaz.com/recomendaciones/bot-books.json` 200 y 16 trozos 200.
- No se ha regenerado ninguna página de lecturas.
