# html:has() → marca fija en <html>: editoriales, Noveris (+v1-shell), herramientas y clubes (25/12/2026)

Sigue a `.ci/has-raiz-medida-familias-2026-12-25.md` (#3052). Rama `perf/has-raiz-familias`.

## Cambios

| Hoja | Reglas | Antes | Después (misma especificidad) | Quién escribe la marca |
|---|---|---|---|---|
| editoriales.css | 82 | `:has(main#contenido[data-editoriales-directory])` | `[data-editoriales-page]:is(html, html#contenido)` | build-editoriales.py (`page_shell(html_attrs=…)`, /editoriales/) |
| editoriales.css | 39 | `:has(main#contenido[data-family="tool"] .tool-findings-block > .spec-ledger)` | `[data-metodologia-page]:is(html, html#contenido.tool-findings-block.spec-ledger)` | build-editoriales.py (/metodologia-editorial/) |
| noveris.css + v1-shell.css | 112 + 24 | `:has(main[data-family="lore"]>#respuesta .lore-figure)` | `[data-noveris-page]:is(html, html#respuesta.lore-figure)` | universo/noveris/index.html (estática) |
| herramientas-index.css | 70 | `:has(main[data-family="tools-hub"])` | `[data-herramientas-page]:is(html)` | build-tools-hub.py |
| clubes-samuel.css | 101 | `:has(main[data-family="lore"]>#guia-rapida)` | `[data-clubes-samuel-page]:is(html, html#guia-rapida)` | clubes-de-lectura/samuel-entre-mundos/index.html (estática) |

- El `:is(html, html#…)` solo sirve para igualar la especificidad: la marca aporta (0,1,0) y el `:is` el resto del argumento antiguo del `:has()`.
- Qué páginas cumplían cada condición (comprobado con soupsieve en todo el HTML versionado y en /editoriales/ generado): solo
  las 5 de la tabla. Las fichas /editoriales/<slug>/ y las de herramientas tienen `.spec-ledger` fuera de `.tool-findings-block`: no casaban.
- herramientas/index.html y metodologia-editorial/index.html se regeneraron con su generador: solo cambia la etiqueta `<html>`.
- Trinquete `tests/test_css_has_raiz.py`: 437 → **9**, más `test_familias_sin_has_raiz` (hojas sin `:has` de raíz, marca en la página y en el generador).

## Verificaciones (hechas)

- `tests/test_css_has_raiz.py` (6) y los 4 de «antes de cada push»: verdes.
- `test_guia_selectores_vivos`, `test_editoriales_css_media_dependencies`, `test_tools_hub_navigation_path_boundaries`,
  `test_ai_discoverability_hubs`, `test_metodologia_history_provenance_attack`, `test_textos_renderizados_lector`: verdes.
- `test-editoriales-metodologia.py`, `test-professional-builders-idempotent.py`, `test-editoriales-builder-parity-v1.py`
  (este último con /editoriales/ generado en temporal y borrado después): OK.
- `build-tools-hub.py --check`, `build-editoriales.py --check`, `check-asset-versions.py --solo-versionado`: OK.
- `puerta_previa.py`: 577 contratos → no se ejecuta en local (norma); la cubre Actions.
- Los parches de medida casan con el CSS publicado (minificado): 82, 39, 112, 24, 70, 101 apariciones.

## NO hecho: medida y aspecto (RAM libre < 2 GB)

Toda la sesión hubo 0,55–1,37 GB libres de 15,8: por la regla no se abrió ningún navegador. Falta, y la PR lleva «NO FUSIONAR» hasta tenerlo:

| Página | Antes (ms/escritura, informe previo, solo esa condición) | Después |
|---|---|---|
| /editoriales/ | 175 + 48 (222 todas) | pendiente |
| /metodologia-editorial/ | 9,5 + 11,9 | pendiente |
| /universo/noveris/ | 34 + 6,3 | pendiente |
| /herramientas/ | 21 | pendiente |
| /clubes-de-lectura/samuel-entre-mundos/ | 20 + 13 + 6 | pendiente |

Para hacerlo (con ≥ 2 GB libres, un navegador a la vez):

1. Parches: `python .ci/has-raiz-familias-parches.py <carpeta>` genera `<carpeta>/{editoriales,metodologia,noveris,herramientas,clubes}.json`.
2. Por página: `node scripts/medir-recalculo.mjs https://davidportodiaz.com/editoriales/` (antes) y lo mismo con `--parche <carpeta>/editoriales.json` (después).
3. Aspecto: `python -m http.server PUERTO` en el worktree (para /editoriales/ hay que generarlo antes: `build-editoriales.py --output .`, ignorado por git) y
   `node scripts/comparar-aspecto.mjs --base http://127.0.0.1:PUERTO metodologia-editorial/ universo/noveris/ herramientas/ clubes-de-lectura/samuel-entre-mundos/ editoriales/`.
   Cerrar el servidor por su PID.
4. Si todo cuadra: rellenar esta tabla, quitar «NO FUSIONAR» de la PR y `gh pr merge <n> --auto --squash`.
