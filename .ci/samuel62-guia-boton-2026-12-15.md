# samuel62: botón de guía (rojo de «Recommendations browser QA») — 2026-12-15

## Causa raíz
- El informe de #2315 atribuía el fallo `waitFor '.dp-guia-boton'` a `/recomendaciones/autores/`. **No es autores**: en el log del run 49543694238 el
  `ok … autores, 5 pasos` sale antes del `FALLO`, y falta el `ok` de `/recomendaciones/editoriales/` (zona `sellos`). `qa/guia-web-browser.mjs`
  imprime `FALLO <mensaje>` sin nombrar la página, de ahí el error de atribución.
- #2262 hizo que el índice de editoriales use `render_hub_index` (como autores). La zona `sellos` de `assets/guia-web.js` seguía apuntando a
  `header.catalogue-author-hero`, `form[data-index-filters]` y `section[aria-labelledby="publishers-list"]`, que ya no existen → <2 pasos → no se
  crea el botón «?». Es una guía desfasada (regresión de #2262), no falta de botón en el generador.

## Cambios
- `assets/guia-web.js`: zona `sellos` con `header.catalogue-hero`, `[data-filter="q"]`, `.catalogue-grid` (mismos títulos que exige el QA). Sin cambio visual.
- Versión `guia-web.js` 8→9 (`scripts/bump-asset-version.py`: v1-shell.js, check-asset-versions.py, hashes).
- `tests/test_guia_indices_componente_comun.py`: los selectores de las zonas `autores` y `sellos` deben existir en el constructor común.

## Comprobado
- Con la web publicada y `GUIA_JS_LOCAL`: `/recomendaciones/editoriales/` ok a 1280 y 390 (3 pasos). Sin el parche, falla igual en vivo.
- `/recomendaciones/autores/` ok a 1280 y 390 (5 pasos), en vivo.
- pytest: test nuevo + test_reparar_en_origen + test_check_reading_data_cobertura + test_gh_listas: verdes.

## Pendiente
- CI de la PR (no esperada). `check-asset-versions.py` completo no terminó en local (lento); lo ejecuta la CI.
- Mejora no hecha: que el QA nombre la página en `FALLO` (qa/, no workflows).
