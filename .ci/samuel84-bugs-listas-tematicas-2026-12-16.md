# samuel84 · ronda exploratoria: páginas de lista y agrupación (2026-12-16)

Zona: géneros, novedades de la semana, listas por tema y catálogo paginado, en la web publicada (davidportodiaz.com).
No hay páginas de saga, serie, colección, premios ni «más leídos» como lista propia en el sitio (el sitemap solo trae
`/recomendaciones/generos/*`, `novedades-de-la-semana`, dos listas por tema y `/recomendaciones/pagina/N/`).

## Fallos arreglados

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| La cabecera del género no suma: «2906 libros (2708 ya publicados y 197 próximos)» = 2905. 14 de 35 géneros, de 1 a 15 libros de diferencia | Abrir `/recomendaciones/generos/infantil/` | Los libros con solo mes o año futuro no son «publicados» (`is_released`) ni «próximos» (exigen día exacto) y la frase los dejaba fuera | `render_genre` cuenta aparte los que faltan: «(X ya publicados, Y próximos lanzamientos y Z sin día de salida confirmado)» | `tests/test_reading_genre_coherencia.py::test_header_split_accounts_for_every_book` y `::test_header_names_the_books_without_exact_day` |
| Un libro sale dos veces en la misma página y en su ItemList: «El niño feliz» (familia y crianza) y «Trilogía rural» (teatro) en «Por dónde empezar» y en «Novedades» | `/recomendaciones/generos/teatro/` | `render_genre` quitaba lo elegido de «Más libros recientes» pero no de novedades ni de próximos | `picked` se excluye de novedades y próximos en el builder (`scripts/build-reading-catalogue.py`) | `::test_pick_that_is_also_a_novelty_is_listed_once` y `::test_no_genre_page_repeats_a_book` |

Clase: «lo que dice la cabecera / listas distintas de una página tiene que cuadrar con lo que se pinta». Lección
`listas-de-genero-coherentes` en `config/lecciones.json`.

## Comprobado sin fallo (60 páginas + todo el catálogo)

- 35 géneros + índice: todo libro listado tiene el género en sus categorías; el número de cabecera coincide con el
  número de libros del catálogo con esa categoría; portada con el mismo ISBN que la ficha; «próximos» todos
  posteriores a hoy y ordenados de cercano a lejano, «novedades» ≤ hoy y de más reciente a más antiguo; ninguno a más de
  2 años; sin duplicados por ISBN dentro de una sección.
- Novedades de la semana (14–20 dic): los 7 recuentos por día coinciden con el catálogo (176 en total).
- Catálogo paginado: 273 páginas, 26.125 tarjetas = cifra de la cabecera; sin ids repetidos; fechas en orden.
- Playwright (chromium, 1280×900): 48 páginas sin errores de consola, sin 4xx/5xx, sin portadas rotas ni
  desbordamiento horizontal. Captura de `/recomendaciones/generos/infantil/` revisada: sin solapes.

## Sin arreglar (y por qué)

- Catálogo `/recomendaciones/pagina/N/`: el orden por defecto pone los próximos lanzamientos al final y de más lejano a
  más cercano (pág. 253–273). Es zona 70 (catálogo) y decisión de orden, no lo toco; queda anotado.
- Obras con varios ISBN y mismo título en la misma lista (p. ej. «Cómo dibujar de todo para niños», «Vinos vol. VIII»):
  parecen tomos o ediciones distintas; sin dato de «misma obra» fiable no se agrupan.
- Zona de PR abiertas (no duplicadas): #2338 (textos de listas/alt), #2325 (fichas), #2337 (más del autor).

## Verificación

- `python -m pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py
  tests/test_lecciones.py tests/test_reading_genre_coherencia.py tests/test_reading_genre_picks.py
  tests/test_reading_week_page.py`: 50 pasan. Los 4 tests nuevos fallaban antes del arreglo.
- Recorrido `qa/recorrido-listas-tematicas.mjs` (base `publicada` o `local`; informe en `qa-artifacts/`): contra la web
  publicada detecta los dos fallos; contra una build con el arreglo debe salir limpio (pendiente de ver tras el
  despliegue).
- Sin cambios en assets JS/CSS (no hay `?v=` que subir).
