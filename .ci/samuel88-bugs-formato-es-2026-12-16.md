# Ronda 88 · formato español de fechas, números y texto (samuel88) · 2026-12-16

Rama `samuel88/bugs-formato-es`. Recorrido: `qa/formato-es-recorrido.mjs` (Playwright, `chromium.launch()`, base `publicada`)
sobre 99 páginas (70 fichas de libro estratificadas por la rotación de `route-sample` + 25 del resto del sitio + portada,
catálogo, cuaderno), más sondas sueltas: orden A–Z de los 3.876 autores (162 páginas de 24), recuentos y plurales con
filtros (1 / 0 resultados), chips de fecha y precio.

## Fallos corregidos

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Pie de cada ficha: «8370 de 26125» (sin punto de millar; el resto del sitio dice «26.125 libros») | Cualquier `/recomendaciones/libros/<slug>/`, final de `<main>`, «Libros recomendados 8370 de 26125» | `assets/v1-editorial-interior-v4.js` interpolaba `entry[1] + 1` y `family[3]` en crudo | `miles()` local (mismo algoritmo que `fmt` de `reading-catalogue.js`); `?v=` de `v1-editorial-interior-v4.js` 17→18 y de `v1-shell.js` 50→51 con `bump-asset-version.py` | `tests/test-pie-hermanas-miles.mjs` |
| «Mostrando 97–192 de 1503 sellos» en las páginas 2..N de los índices y «Mostrando 25–48 de 1503 libros.» en las del sello | `/recomendaciones/autores/2/…` (3.876 autores) y páginas ≥2 de un sello grande | `hub_static_count` y la línea `catalogue-count-line` del sello escribían el recuento con `str()`/f-string, mientras la primera página y el JS usan punto (`1.500 sellos`) | `scripts/miles_es.py` (`miles()`), usado en ambos sitios | `tests/test_formato_es_miles.py` (+ ajustado el esperado de `tests/test_indices_componente_comun.py`) |
| Ficha de editorial de manuscritos: historial «2026-10-04 — Verificado en la página oficial…» y meta descripción «comprobado el 2026-10-04» | `/editoriales/uzanza-editorial/` | `render_detail` pintaba `event["date"]`/`verified_at` ISO en el texto | `fecha_larga_es()` + `render_history()` en `scripts/build-editoriales.py`; `datetime=` sigue ISO | `tests/test_editoriales_fechas_es.py` |

Clase: «cifra o fecha que el builder/JS escribe a mano sin pasar por el formateador español». Los tres casos pasan ya por
un formateador único por lenguaje (`miles()` Py/JS, `fecha_larga_es`).

## Comprobado sin fallo (nada que arreglar)

- Cruce de 70 fichas con `data/reading-catalogue/libros/*.json`: todos los precios mostrados están en los datos (`12,95 €`,
  sin punto decimal, sin `NaN`, sin `0,00 €`); fecha en castellano presente; «Novedad»/«Próximamente» coherentes con la
  fecha (futuras, sin «publicado»); páginas coinciden.
- Orden A–Z de autores (3.876): 0 inversiones con `Intl.Collator('es')`, incluidas las «Á…» tras la «A» y sin «Ñ» al final.
- Plurales con filtros: «1 libro / 1 autor / 1 sello», «0 libros», «Ver 1 libro»; chips «Publicado desde 10/12/2026»,
  «Hasta 12,95 €».
- Sin errores de consola ni 4xx/5xx salvo un 429 de GoatCounter (tercero) y `/lecturas/` (URL que probé yo, 404 real,
  zona de la ronda 89).

## Sin arreglar, con motivo

- «Última comprobación 2026-10-03» (ficha y tarjeta de `/editoriales/`) y `/cuaderno/temas/*` «Revisión … 2026-08-21`: ya los
  arregla **#2338** (samuel81, `scripts/fecha_es.py`); no se duplica. Mi parche de `build-editoriales.py` toca otras líneas
  (historial y meta descripción), que #2338 no cubre.
- Cabecera de géneros «Fantasía: 2168 libros en este catálogo (1965 ya publicados y 203 próximos…)» sin punto: es la frase que
  reescribe **#2340** (samuel84) y su test lee `(\d+) libros`; formatearla aquí rompería su contrato. Pendiente tras su fusión.
- Recuentos de 4 cifras en prosa de la ficha («1656 páginas», `etiqueta_paginas`): son válidos según la RAE (4 cifras sin
  separador) y vienen de `reading_titles.etiqueta_paginas`, que también escribe `descripcion_breve` en los datos. No se
  cambia sin decisión; se arregla solo desde 5 cifras (los contadores del sitio sí ponen punto desde 1.000).
- Títulos con comillas rectas o inglesas (`“Derecho de Familia”`) vienen tal cual de la editorial: dato, no formato.
- `assets/catalogue-authors.js` (`Mostrando N de M` crudo) ya no lo carga ninguna página (solo lo nombran tests y el
  registro de versiones): código muerto, no se toca.
- «ñ» no casa con «n» en el buscador (`#q=nandu`): decisión explícita de `normalize` (`(?<!n)̃`); zona de la ronda 76.

## Verificaciones y límites

- `python -m pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_formato_es_miles.py tests/test_indices_componente_comun.py tests/test_editoriales_fechas_es.py`: pasan.
- `node --test tests/test-pie-hermanas-miles.mjs`: pasa.
- `python scripts/build-editoriales.py --data data/editoriales.json --output <tmp>`: genera las 150 fichas; las únicas fechas ISO
  visibles que quedan son las de #2338.
- No ejecutable en el worktree ligero: `build-reading-catalogue.py --check`, `check-asset-versions.py` y los tests que leen
  `recomendaciones/` o `editoriales/` (el árbol generado no está en git ni en el sparse checkout, ADR 0002); los cubre la CI.
  Lo generado no va en git, así que no hay salida que regenerar.
- Falla antes / pasa después: los tres tests nuevos dependen de `miles_es.py`, de `miles` en el JS y de `fecha_larga_es`,
  que no existían en `origin/main`.
- Los 3 `recomendaciones/*/index.html` autorizados se reescriben en el índice por el bump (`?v=`); en el árbol van
  `skip-worktree` por el sparse checkout.

## Continuar

Prompt: «Repo web-escritor. Tras fusionarse #2338 y #2340, revisa en la web publicada que «Última comprobación» y la cabecera de
géneros salen en castellano con punto de millar; si no, aplica `fecha_larga_es`/`miles()` (ver `.ci/samuel88-bugs-formato-es-2026-12-16.md`).»
