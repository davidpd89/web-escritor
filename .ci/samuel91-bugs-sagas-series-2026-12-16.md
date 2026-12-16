# Ronda sagas, series y obras relacionadas (samuel91, 16/12/2026)

Zona: orden de lectura de sagas, tomos, ediciones de una misma obra, «También te puede interesar» y listas de obras de autor.

## Cómo se recorrió

- Datos: 1.466 sagas de `data/reading-author-texts/*.json` cruzadas con los 26.125 libros publicados de
  `data/reading-catalogue.json`, cargando el builder como módulo (sin volcar las 18.000 fichas: el disco va justo).
  Comprobado: entradas repetidas por clave de obra, orden por número de tomo, relacionados de **todos** los libros
  (propio, repetidos, otra edición del propio libro).
- Autores: 60 fichas de autor (30 con más obras + 30 con saga) renderizadas dos veces: orden estable y sin enlaces repetidos
  dentro de ninguna lista (0 repeticiones).
- Navegador: `qa/sagas-series-lector.mjs publicada` (Playwright, `chromium.launch()`): 120 sagas y hasta 200 fichas de tomo
  en la web publicada. 0 errores de consola, 0 respuestas 4xx/5xx, 0 incoherencias en el orden publicado.
  No hay enlaces «anterior/siguiente» entre tomos en el diseño aprobado; solo la frase «libro N de M».

## Fallos

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| 15 fichas recomiendan otra edición de sí mismas (p. ej. «La hermana sombra (… Las Siete Hermanas 3)» ↔ «(… Las Siete Hermanas)», «Cambiar el juego (Game Changers 1)» ↔ «Cambiar El Juego / Game Changer», «El sonido del amor (Books4pocket narrativa)» ↔ «(Titania fresh)», «El maestro y Margarita (13/20)») | `related_reciprocal(...)` de cada libro frente a `related_work`; la lista final contiene una edición de la misma obra | `related_work` cuenta como «entrega» cualquier número entre paréntesis (también «Books4pocket», «13/20», «28 Días…», el número de colección); si solo una edición lo lleva, las claves difieren y `_related_base`/`related_reciprocal` no las ven como la misma obra | `same_work_as(anchor, otro)`: frente al libro propio, el número separa solo si **los dos** lo llevan; entre dos recomendados ajenos sigue separando como antes («(Libro 1)» ≠ «(Libro 2)») | `test_el_numero_de_coleccion_no_hace_de_otra_edicion_otra_obra` (sintético, falla en `HEAD`) y `test_ninguna_ficha_recomienda_otra_edicion_de_si_misma` (todo el catálogo) |
| «Orden de lectura: libro N de M» y JSON-LD `#orden-saga` marcan la entrada equivocada cuando una saga lista dos entregas que solo se distinguen por el paréntesis («Justice Society of America (2007)» / «(2022)», «Harley Quinn (2013-2016)» / «(Rebirth, 2016)») | Ficha de «Justice Society of America (2022)»: decía «libro 2 de 3» y marcaba las dos posiciones como esta ficha | `edition_key` descarta los paréntesis; `titles.index(key)` devolvía siempre la primera entrada y el ItemList marcaba todas las coincidentes | `saga_position(saga, titulo)`: con varias entradas de la misma clave elige la que más palabras de paréntesis comparte con el título (empate: la primera); se usa en la frase y en el ItemList | `test_la_posicion_en_la_saga_distingue_entradas_con_la_misma_clave`. Hoy ninguna ficha publicada de esas sagas existe en el catálogo: es clase latente |

## Revisado y sin fallo

- Orden por número de tomo: 1 saga «desordenada» por mi heurística («Tokyo Girls» → «Tokyo Girls II», dos series seguidas, correcto).
  Números repetidos en «Rosa y el gato Rosalino» (el «4 cuentos» del título, correcto).
- Relacionados: 0 casos del propio libro, 0 repetidos dentro de una lista.
- «Fábulas para niños (Vol.15)» ↔ «(Vol.17)»: son dos tomos distintos, correcto.
- Autores con muchas obras: orden estable entre dos renders y sin duplicados por lista.

## Sin arreglar / fuera de alcance

- «Los Gamers Piratas» figura en dos textos de autor (Roberto Santiago con 5 tomos, Eduardo de los Santos Molina con 4, sin el tomo 1).
  La ficha usa el texto del primer autor, así que «libro 3 de 5» es coherente; la lista del segundo autor está incompleta.
  Es contenido del texto propio, no del builder: queda como pendiente de datos.
- 1.357 sagas listan títulos que no están en el catálogo (enlazan a Amazon): esperado.
- Una ficha sin número frente a una edición numerada del mismo título (p. ej. «Saga (Bolsillo)» y «Saga (Libro 1)») se trata ya como la
  misma obra solo frente al libro propio; no se ha tocado la política entre recomendados ajenos.

## Verificaciones

- `python -m pytest tests/test_reading_related_books.py` → 12 passed (10 min por los tests de catálogo completo; el sintético tarda 3 s y falla antes del arreglo).
- `tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_book_saga_jsonld.py` → 39 passed.
- `qa/sagas-series-lector.mjs publicada`: 120 sagas, 0 hallazgos, 0 red, 0 consola (la web publicada aún no lleva el arreglo; los 15 casos son del builder y no los recorre el script).
- Salida del builder no versionada (`recomendaciones/` no está en git): sin regeneración que subir. No se tocan assets JS/CSS (sin `?v=`).

## Pendiente

- CI de la PR y fusión automática.
- Texto propio de Eduardo de los Santos Molina (tomo 1 de «Los Gamers Piratas»).

## Prompt para continuar

«En C:\GIT\web-escritor, PR de samuel91/bugs-sagas-series: espera los checks requeridos (python scripts/esperar_requeridos.py) y, si todo está verde, `gh pr ready` + `gh pr merge --auto --squash`. Informe en .ci/samuel91-bugs-sagas-series-2026-12-16.md.»
