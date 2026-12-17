# jefe19: selectores muertos en guia-web.js (2026-12-16)

Origen: línea de .ci/PENDIENTES.md (samuel67, clase del fallo de #2317). Rama `guia-selectores-muertos/arreglo`.

## Causa y clase
La guía salta sin avisar el paso cuyo selector no existe; con menos de dos pasos ni pone el botón «?». Lo único que
lo notaba era qa/guia-web-browser.mjs (con un timeout sin página ni selector). Clase: cualquier selector de
guia-web.js sin elemento en lo que emite su generador.

## Cambios
- `tests/test_guia_selectores_vivos.py` (sin red): genera la muestra del catálogo con el builder real
  (`tests/reading_muestra.py`) + `/editoriales/` (build-editoriales.py) + páginas estáticas, y exige que CADA selector de
  CADA zona case en alguna página de su zona. Comprobador mínimo propio (CI no tiene bs4). `OPCIONALES` lista, con
  motivo, los que dependen de los datos. Incluye caso con selector inventado.
- Hallazgo real: zonas `emociones` y `emocion` (páginas que no existen desde #2103) y el paso `nav.home-paths` de la
  portada (revertido en #2103) estaban muertos → eliminados de `assets/guia-web.js`.
- `qa/guia-web-browser.mjs`: FALLO siempre con página y ancho (también en timeouts) y, si falta el botón «?» o un paso
  obligatorio, nombra el selector muerto y el paso.
- `config/lecciones.json`: lección `guia-selector-sin-elemento` (control: test + QA).

## Comprobado
- Con el guia-web.js anterior el test falla con 9 selectores muertos (inicio nav.home-paths, emociones ×3, emocion ×5);
  con el nuevo pasa (5 tests, 6 min en local con la máquina cargada).
- pytest test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_guia_indices_componente_comun: 42 passed.
- `node --check` del QA y lectura de pasos por zona desde guia-web.js: OK.

## Pendiente
- El QA de navegador (qa/guia-web-browser.mjs) no se ha ejecutado en local contra una web servida; solo sintaxis y parseo. Lo ejerce CI.
- No se ha subido la versión `?v=9` de guia-web.js en v1-shell.js (ADR 0006 fase 2: la huella manda); si un check lo pide, bump aparte.
- Las zonas generadas por scripts distintos del builder del catálogo y de build-editoriales (p. ej. atlas, convocatorias) se leen de las páginas estáticas del repo.
