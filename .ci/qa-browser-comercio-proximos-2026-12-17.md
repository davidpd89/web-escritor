# Recommendations browser QA: comercio (Goodreads) y próximos (17/12/2026)

## Causa de cada fallo
1. **`qa/reading-commerce-browser.mjs` — aserción desactualizada, no el generador.** La ficha enlaza a
   `https://www.goodreads.com/search?q=<isbn>` a propósito desde #2334 (`ef7fe2d9b63`, 15/12): `/book/isbn/<isbn>` da
   404 cuando Goodreads no tiene la edición (4 de 49 fichas). Ese cambio ya tiene su propio test
   (`tests/test_enlace_goodreads_ficha.py`, que *prohíbe* `/book/isbn/`) y actualizó `qa/catalogue-ratings-trust.mjs`,
   pero dejó `reading-commerce-browser.mjs` con la regex vieja: de ahí el rojo en main desde el 15/12. Revertir el
   generador reintroduciría el 404, así que se corrige la aserción (`/search\?q=\d{13}$/`).
2. **`qa/reading-upcoming-browser.mjs` — el script leía mal el contador.** La web escribe los miles con punto
   («1.787 libros») y el script hacía `Number(label.match(/^(\d+)/)[1])` → 1, y fallaba «hay más de una página de
   próximos». No era un fallo de paginación: los próximos eran 1.787. Mismo patrón que `facet-count-parity` (otra tarea).
   Arreglo: helper `qa/lib/numero-es.mjs` (`enteroEs`) que entiende el punto de millar.

## Prueba que falla antes y pasa después
`tests/test_qa_comercio_proximos.py` (3 tests): antes del arreglo 2 fallaban (la regex de comercio rechazaba el href que
arma `assets/reading-catalogue.js`; próximos seguía con `match(/^(\d+)/)`); después pasan los 3. Más
`qa/lib/numero-es.test.mjs` (lanzado desde el test de Python): `1.787`→1787, `5.353`→5353, `1.234.567`, `24`, `1`, error si
no empieza por número.

## Verificado
- `python -m pytest tests/test_qa_comercio_proximos.py tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_enlace_goodreads_ficha.py tests/test_salida_qa_js.py` → 53 passed.
- **NO comprobado de extremo a extremo**: los HTML generados (`recomendaciones/index.html`) no se versionan y
  `materializar_generados.py` tardó más de 9 min sin acabar, así que no se ejecutaron los dos `.mjs` contra un sitio
  construido (se cortó y se cerraron los procesos). Lo comprobado es el test de unidad y la lectura de qué genera la
  ficha. Tras `total`, `reading-upcoming-browser` aún tiene aserciones (24 libros, orden, página 2, recarga, última
  página) que el CI no llegó a mostrar porque la primera ya fallaba: si alguna falla, saldrá en el run de la PR.
- Contratos en main tras fusionar del último main (`e2d8715`) seguía `in_progress` (el anterior, `ad6d854`, en
  failure): no se ha hecho `gh pr ready` ni auto-merge. La PR #2412 queda en borrador.

## Pendiente / no tocado
- `catalogue-mobile-discovery.mjs` y `catalogue-facet-count-parity.mjs` los lleva otra tarea; mientras sigan rojos, el
  workflow completo seguirá en rojo aunque estos dos pasos pasen.
- No se ha cambiado ningún workflow ni `--admin`.
