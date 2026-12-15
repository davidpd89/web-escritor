# PR rojas por «Contratos Python» — 2026-12-15

Las tres eran fallos reales de su PR (no flaky, no choque con main, no timeout). Content-indexes (catálogo) no se ha mirado, por encargo.

## #2306 (samuel49/sellos-finos) — Contratos Python 1/3
- Causa: `tests/test-check-navigation-coverage-territories.py` → `FAIL: navigation coverage has 21 issue(s)`, p. ej. `mapa-del-sitio/index.html <main>: excluded article linked: /recomendaciones/editoriales/benvil/ (... sitemap=false, searchIndex=false)`. La PR saca del sitemap los sellos finos (noindex) pero el mapa del sitio los seguía enlazando.
- Acción: `render_map` no enlaza sellos finos (`publisher_is_thin`); quitados los 21 `<li>` de `mapa-del-sitio/index.html` (los 21 del log); test nuevo en `tests/test_reading_publisher_thin.py`.
- Verificado en local: pytest de reparar_en_origen, check_reading_data_cobertura, gh_listas y publisher_thin (40 ok). NO se pudo ejecutar el contrato de navegación completo en local (necesita sitemap.xml generado); la reconstrucción completa del catálogo se abortó por lenta. Pendiente: lo confirma la CI.
- Estado: empujado a la rama de la PR.

## #2302 (samuel47/filtros-ui) — Contratos Python 2/3
- Causa: `test_reading_catalogue_navigation_ux ... AssertionError: 'derecho' != 'sin-genero'` (línea 48). La PR deja de ofrecer «Sin género indicado» si ningún libro lo tiene, y el test exigía que fuese siempre el último.
- Acción: el test acepta su ausencia si ninguna ficha es «sin-genero»; si está, debe ir último.
- Verificado en local: ese test pasa; 42 ok. 3 fallos locales (`CatalogueDealsAndFilters`) por falta de `recomendaciones/index.html` generado (entorno local, no salían en la CI).
- Estado: empujado.

## #2317 (samuel62/guia-boton-autores) — Contratos Python 3/3 + Comprobaciones del artefacto
- Causa: `assets/v1-shell.js: file content changed but ?v=47 was not bumped (hash 5ac74c4d6e63... != recorded 9ae3c4b3e7e8...)`. La PR sube guia-web.js a v9 dentro de v1-shell.js sin subir v1-shell.js.
- Acción: `python scripts/bump-asset-version.py v1-shell.js 48` (95 ficheros + hash).
- Verificado en local: `test_check_asset_versions_rapido` y los tres tests previos al push (36 ok). El checker completo no terminó en local (31 k páginas).
- Estado: empujado.

## Pendiente
- Confirmar verde en CI de las tres. Worktrees `.worktrees/rojo23xx` borrados.
