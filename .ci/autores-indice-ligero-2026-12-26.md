# Índice ligero de autores y editoriales — 26/12/2026

**Estado: commit local, SIN push ni PR.** El último run completado de «Contratos en main tras fusionar» en main
(51963999273, f9c87997) es failure: `tests/test_catalogue_index.py::test_script_paints_from_the_view_and_falls_back_to_the_whole_index`
busca en el JS la ruta literal de la vista, que #3216 cambió por `VIEW_PATH`. Sigue rojo en la cabeza de main
(rebasado sobre origin/main el 26/12, la cadena no está) y lo arregla #3233 (`fix/prueba-indice-vista`, abierta). Norma:
con main rojo no se empuja. Cuando #3233 esté en main: `git rebase origin/main`, un push y abrir la PR con el cuerpo de abajo.

**Actualización 26/12 (tarde): sigue SIN push ni PR.** #3233 ya está en main y la rama está rebasada sobre origin/main
(6385de86df5, #3240) sin conflictos; puerta corta + `tests/test_indice_autores_ligero.py`: 68 passed. Pero main sigue rojo
por OTRA causa: el último run completado de «Contratos en main tras fusionar» (51975455619, 8d41d418, #3235) falla en
`tests/test_qa_servidores_rutas_publicas.py::test_servidores_qa_usan_resolutor_comun` (`qa/proxy-publicada.mjs` sin
`qa/lib/public-path.mjs`, de #3222), y en el worktree rebasado también falla. Lo arregla #3242 (`fix/proxy-ruta-publica`,
abierta). Cuando #3242 esté en main: `git rebase origin/main`, puerta corta, un push y `gh pr create --body-file` con el
cuerpo de abajo (NO FUSIONAR, sin auto-merge). No se corrió `puerta_previa.py` (se hará antes de ese push).

Rama `perf/autores-indice-ligero` (worktree `.worktrees/autores-indice-ligero`). Encargo del jefe a partir de la observación 1 de
`.ci/qa-visitante-2026-12-26.md` (#3220): buscar en `/recomendaciones/autores/` bajaba las 80 páginas del índice.

## Cambios
- `scripts/build-reading-catalogue.py`: `hub_index_files(spec, rows)` saca de las MISMAS tarjetas que pintan las páginas
  (`hub_cards`) tres ficheros por índice (autores y editoriales tenían el mismo problema: 80 y 39 páginas):
  - `recomendaciones/indice-<clave>.json`: los data-* de cada tarjeta, en el orden de las páginas, formato 2 (columnas y
    diccionario, `encode_catalogue_index`), sin el texto de búsqueda.
  - `recomendaciones/indice-<clave>-textos.json`: lo que `data-search` añade al nombre (títulos e ISBN; en sellos, el grupo).
  - `recomendaciones/tarjetas/<clave>-N.json`: el HTML de 12 tarjetas seguidas (fila // 12).
  - La página 1 lleva `data-catalogue-tarjetas="12"`. `encode_catalogue_index` ya no exige columna `isbn`.
- `assets/reading-catalogue.js`: en autores y sellos (`data-catalogue-hub`) la hidratación lee el JSON; si falla o no casa
  (versión, total, columnas), lee las páginas como antes. Los textos se piden al entrar en el buscador o si la dirección
  trae `#q=` (y se esperan al buscar); el HTML de cada tarjeta, de su fichero al pintarla (si falla, de su página).
- Registrados como generados: `.gitignore`, `materializar_generados.py`, `ci_content_lane.py`, `publish-reading-refresh.py`
  (más la regex de `tarjetas/(autores|editoriales)-N.json`).
- `tests/test_indice_autores_ligero.py` (6 pruebas, sin red ni catálogo).

## Verificado
- Equivalencia con guion sobre el índice real construido en local (solo índices): 3.803/3.803 autores y 1.842/1.842 sellos
  con los mismos data-* (incluido `data-search` rehecho por el JS) y el mismo HTML que en las páginas; versión igual a la de
  producción (`8c748b34395ae7d6`).
- 100/100 búsquedas al azar en autores y 50/50 en editoriales (nombres, apellidos, sin tildes, trozos) con el mismo
  recuento y las mismas 24 tarjetas en el mismo orden, en Chromium real, antes y después.
- Visitante en navegador real (servidor local con brotli, HTTP/1.1; PC y Pixel 7 con 4G lento + CPU 4x), medianas:
  - Primera búsqueda autores: móvil 9,3-12,5 s → 1,7-4,7 s tras la última tecla; 1.733 KB → 459-476 KB.
    PC: 1.733 KB → 500-835 KB (índice + textos ~450 KB; el resto, tarjetas de los resultados intermedios al teclear y fotos).
  - Primer toque en «Próximamente» (autores): PC 1,6 s → 0,8 s, móvil 11,5 s → 5,0 s; 1.711 KB → 233 KB.
  - Volver atrás desde la ficha: móvil 7,6 s → 2,1 s; PC 1,6 s → 0,8 s; ~1,9 MB → ~180 KB.
  - Editoriales, primera búsqueda: móvil 4,8 s → 1,4 s; 939 KB → 341 KB.
  - Con y sin tildes, uno que no existe («0 autores. Hay una opción…»), borrar, pestañas, atrás: mismos textos y recuentos.
- Si el JSON da 404, el JS lee las 79 páginas y encuentra lo mismo; si fallan los ficheros de tarjetas, la tarjeta sale de su página.
- Pruebas: puerta corta de la norma + tests del índice (79), `test_indices_componente_comun`, `test_materializar_generados`,
  `test_reading_publish_paths`, `test_arbol_publicado`, `test_ficheros_pr`, `test_carga_escribe_solo_lo_publicable`,
  `test_ci_diff_tres_puntos`, `test_radar_caducadas_dia`, `check-js-lint`, `check-runtime-scoping`, `check-analytics-taxonomy`.
- Presupuesto: `catalogue-runtime` 294.279 B ≤ 299.008 (+2,3 KB de JS). Los JSON nuevos no entran en ningún presupuesto.

## No cumplido / pendiente
- Objetivo < 200 KB: se cumple en volver atrás (~180 KB) y queda cerca en la primera pestaña (233 KB), pero NO en la
  primera búsqueda (~450 KB). El buscador promete «Nombre, libro o ISBN»: los títulos e ISBN son ~300 KB brotli y sin ellos
  los resultados cambian. Bajar de 200 KB pide buscar primero por nombre y añadir títulos después (cambia lo que se ve):
  decisión de David.
- Tras la primera carga, cambiar a «Próximamente» ya no es instantáneo (antes todo el HTML estaba bajado): 0,24 s en PC y
  1,4 s en móvil 4G lento en local (29 ficheros de 2 KB por HTTP/1.1; en producción va por HTTP/2). Mejora posible: agrupar
  los ficheros de tarjetas por pestaña.
- Si falla `indice-<clave>-textos.json` (dos intentos), la búsqueda dice «No se pudo cargar el buscador. Vuelve a intentarlo»
  como en el catálogo de libros, en vez de leer las páginas.
- `test-catalogue-performance-budget-coverage.py` y la puerta completa (482 contratos) necesitan el catálogo construido:
  los cubre Actions. `tests/test_catalogue_index.py` (catálogo entero) no se corrió en local.
- QA tras el despliegue en producción.

## Cuerpo de la PR (listo para `gh pr create --body-file`)

NO FUSIONAR: la revisa el jefe.

### Summary
- Buscar en /recomendaciones/autores/ (y en /editoriales/, mismo problema: 39 páginas) bajaba todas las páginas del índice
  (80; 1,7 MB comprimidos). Ahora `build-reading-catalogue.py` escribe `indice-<clave>.json` (data-* de cada tarjeta),
  `indice-<clave>-textos.json` (títulos e ISBN para buscar) y `tarjetas/<clave>-N.json` (HTML de 12 tarjetas), todo sacado
  de las mismas tarjetas que las páginas. `reading-catalogue.js` los usa y, si fallan, lee las páginas como antes.
- Sin cambios de diseño: tarjeta, textos, pestañas, `#q=`, atrás/adelante y versión sin JS iguales.

### Evidence
- Equivalencia: 3.803/3.803 autores y 1.842/1.842 sellos con data-* y HTML idénticos a las páginas (guion).
- 100/100 búsquedas al azar (autores) y 50/50 (editoriales): mismo recuento y mismas 24 tarjetas, en el mismo orden.
- Navegador real (Playwright; PC y Pixel 7 con 4G lento + CPU 4x), antes → después:
  - Primera búsqueda de autores: móvil 9,3-12,5 s → 1,7-4,7 s; 1.733 KB → ~470 KB.
  - Primer toque en «Próximamente»: PC 1,6 s → 0,8 s; móvil 11,5 s → 5,0 s; 1.711 KB → 233 KB.
  - Volver atrás desde la ficha: móvil 7,6 s → 2,1 s; ~1,9 MB → ~180 KB.
  - Editoriales, primera búsqueda: móvil 4,8 s → 1,4 s; 939 KB → 341 KB.
- No se alcanza < 200 KB en la primera búsqueda (~450 KB): los títulos e ISBN que promete el buscador pesan ~300 KB.
- 6 pruebas nuevas (`tests/test_indice_autores_ligero.py`); `catalogue-runtime` 294.279 B ≤ 299.008.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
