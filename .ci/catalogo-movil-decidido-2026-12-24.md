# Catálogo en el móvil: filas 002, 004 y 005 cerradas (24/12/2026)

Encargo del jefe (24/12; David delegó la decisión). Rama `jefe/catalogo-movil-decidido`, un commit por punto para
poder revertir uno solo. Se borran las filas `.ci/pendientes/catalogo-movil-david/2026-12-17-002`, `-004` y `-005`
(de la 005 solo quedaba el enlace al cuaderno).

## Cambios

- **a) 002, cabecera** (`assets/reading-catalogue.css`, solo `max-width:700px`): la cabecera pasa a rejilla. El h1
  «Catálogo» (texto) a la izquierda, Telegram y Discord a la derecha en la misma línea y «Resumen de la semana»
  debajo, solo. El HTML y el escritorio no cambian.
- **c) 005, estado vacío** (`scripts/build-reading-catalogue.py`, `assets/reading-catalogue.js`): se quita
  «Explorar las guías de lectura» (/cuaderno/). Queda el botón «Quitar filtros», que llama a `clearAll`. Solo sale
  si hay libros y filtros.
- **b) 004, fila de chips** (builder, CSS, JS):
  - La fila de grupos ya no tiene scroll lateral. Ocupa como mucho 2 líneas: el CSS fija el alto y el JS
    (`fitGrandRow`) esconde por el final los chips que no caben, sin CLS.
  - El último chip es «Ver todas», que abre la hoja (`dialog.genres-sheet`) ya existente. La hoja tiene todos los
    géneros con libros sacados de los datos (`genre_hubs`), en orden alfabético y como enlaces `<a href>` rastreables
    sin JS, en 2 columnas en el móvil, con buscador y sin imágenes.
  - `genre_menu` reutiliza la misma hoja a través de `genres_sheet`.
  - Se mantienen el orden y los 8 grupos fijos de la maqueta 4 (David, 23/12; los exige
    `qa/reading-catalogue-browser.mjs`). «Más usados» = los grupos con libros que caben en 2 líneas.
- QA: `qa/reading-catalogue-browser.mjs` comprueba que no hay scroll lateral, que la fila ocupa 2 líneas como mucho,
  que «Ver todas» es el último chip y se ve, y que la hoja tiene enlaces, 2 columnas en el móvil y se cierra con
  Escape. Contratos nuevos en `tests/test_catalogo_movil_decidido.py`.

No se han tocado el panel Filtrar (ni alto ni posición), las tarjetas, los precios ni la portada.

## Verificado (local, Playwright headless con perfil temporal, ya cerrado)

Prueba sobre el HTML de producción de las 11:50 con la fila generada por el builder nuevo y el CSS y el JS del worktree.

| Ancho | Líneas de chips | Scroll lateral | «Ver todas» visible | Desborde | Objetivos < 24 px | CLS |
|---|---|---|---|---|---|---|
| 320 | 2 (3 grupos + Ver todas) | no | sí | no | 0 | 0 |
| 390 | 2 (3 grupos + Ver todas) | no | sí | no | 0 | 0 |
| 1280 | 1 (8 + Ver todas) | no | sí | no | 0 | 0,0014* |

\* El 0,0014 a 1280 px ya está en producción y es idéntico sin el cambio: lo provoca `dp-telegram-fab`, no la fila.

- Hoja a 320, 390 y 1280 px: se abre con el teclado, el foco queda dentro, `aria-expanded` pasa a true, tiene 39
  enlaces y 2 columnas en el móvil (3 a 1280). Escape la cierra y devuelve el foco a «Ver todas».
- Cabecera a 320 y 390 px: los iconos quedan en la línea del h1 y «Resumen de la semana» debajo.
- Estado vacío a 390 px: no hay enlace a /cuaderno/. «Quitar filtros» vuelve al catálogo.
- pytest: `test_catalogo_movil_decidido`, `test_filtros_fila_arriba` y la batería previa al push, en verde (ver PR).
  `test_reading_catalogue_approved_design` no se puede correr en local sin `data/` (worktree parcial): lo cubre Actions.

## Capturas

- Antes: `C:\GIT\web-escritor\.ci\capturas\catalogo-movil-2026-12-24\antes-390.png`, `antes-320.png`,
  `antes-1280.png`, `antes-390-vacio.png`.
- Después: `C:\GIT\web-escritor\.ci\capturas\catalogo-movil-2026-12-24\despues-390.png`, `despues-320.png`,
  `despues-1280.png`, `despues-390-hoja.png`, `despues-390-vacio.png`.

## Incidencias y pendientes

- El git local iba muy lento por la carga del disco: el `wt.py nuevo` y el `sparse-checkout` se cortaron a los
  10 min. El worktree se rehízo como parcial sin `data/`, y los commits se hicieron con un índice temporal.
- Main estaba en rojo a las 10:35 (`test_reading_texts_aligerar`: «compute lee slug»), sin relación con esta PR (ver
  la salida del worker).
- Pendiente: la QA tras el despliegue en producción (`qa/reading-catalogue-browser.mjs`) y que David dé el visto bueno
  a lo visual.
