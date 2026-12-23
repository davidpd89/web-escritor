# QA del catálogo en rojo desde el 20/12: una sola regla del listado (23/12/2026)

PR: https://github.com/davidpd89/web-escritor/pull/2781 (rama `fix/qa-catalogo-rojo-2026-12-23`, auto-merge squash).

## Diagnóstico (con datos)

- `recommendations-browser-qa.yml` está rojo en main desde 301ed61ee (#2577). Último verde: de693ec01 (run 50618217638).
  Línea base fresca sobre main c61324140: run 51345059831, con 15 pasos rojos.
- **El cliente estaba bien y lo que fallaba era el oráculo.** Cinco QA tenían su propia copia de la regla:
  - paridad: los 20 fallos son todos `orden=precio_*`. El motor deja fuera, a propósito, los libros sin precio en ese formato (#2617) y el oráculo no lo hacía;
  - random-walk, interaction-matrix, filter-matrix y facet-count-parity: miraban `tipo`/`gen` en `categories`. Las rutas de Amazon (#2686, #2728) exigen que tipo, gen, sub y grande se cumplan en la MISMA ruta;
  - sequence-fuzz y lector-estado: leían el hash con una lista fija de 4 facetas (`tipo=…` marcada salía «sin hash»);
  - novedades: el enlace a Kindle lleva los demás filtros por diseño (#2577, `syncMode`);
  - facet-count-dependent: esperaba 60 ms fijos y leía el contador de la opción anterior (31 en lugar de 1.318).

## Cambio (método)

- `assets/reading-catalogue.js`: bloque puro `// <reglas-catalogo>` (`catalogueRules`). Contiene la vista por defecto (publicados, próximos, novedades y todos, con `data-dates`), la portada provisional, las fechas, las rutas, los grupos y el orden por precio. El motor lo usa con su memo; el comportamiento no cambia.
- `qa/lib/reglas-catalogo.mjs`: lee el bloque del motor (sin copia) y ofrece `casaFacetas` y `enListado`. Los QA del navegador usan el `catalogueRules` global de la página.
- `tests/test_reglas_catalogo_unica.py`: comprueba que el bloque existe y que el motor lo usa, que no vuelven copias a `qa/`, y que la regla da lo esperado con node en casos sintéticos.
- Fila `.ci/pendientes/actions/2026-12-17-fusion-021-…` con nota: la racha sí se vio (pulso 51306649607), pero no la paró nada. Desde #2754 la QA pesada no corre en las PR y ocho PR cambiaron el catálogo sin ella.
- Fila nueva `.ci/pendientes/actions/2026-12-23-qa-catalogo-7-rojos-de-recommendations-b.md` con los 7 rojos que no son del filtro.

## Verificado

- En local: ESLint y `node --check` de lo tocado; `tests/test_reglas_catalogo_unica.py` (3 OK); los tests rápidos de la norma (54 OK); `test-busqueda-*.mjs` y `test-novedades-ultimos-30-dias.mjs` OK; `pendientes_indice.py --comprobar` OK.
- La reproducción en navegador local no fue posible: con la máquina saturada, Chromium no arranca en 180 s. Para eso preparé un proxy, `C:/tmp/qa-proxy/proxy.py`, que sirve `assets/` local y el resto desde la web publicada; queda útil en una máquina libre.
- QA en la rama: run 51370820664. El resultado está en la sección «Resultado del run».

## Pendiente

- Los 7 QA rojos ajenos a la regla: guia-web, reading-catalogue-browser (fuente al 200 %), intake (ficha de autor o sello sin libros), commerce (prefijo del título), mobile-discovery, type-selector (rediseño D6) y user-profiles (casillas grupo/genero ocultas). Ver la fila nueva. Mientras sigan, el workflow entero no puede salir verde.
- `puerta_previa.py` elige 186 contratos: los cubre Actions.

## Resultado del run

- Run 1 sobre la rama, 51370820664 (commit 0b75e3a). Pasan: paridad (432 consultas), sequence-fuzz, facet-count-parity (1.540 opciones), novedades, paginación estática y la búsqueda por ISBN.
  - Siguen 4 de la familia del filtro, todos por el QA y no por la web:
    - random-walk y facet-count-dependent cambiaban solo el hash estando en `/recomendaciones/kindle/` o `/audiolibros/` (lo dejó así un paso anterior con un solo formato), y ahí manda la ruta. Eso explica el 31 ≠ 1.318 y el «sub=autoras 1 ≠ 0»; abierto en directo daba «1 libro», lo correcto;
    - la pestaña gemela del paseo abría `/recomendaciones/` y no la ruta;
    - filter-matrix contaba etiquetas para las rutas de Amazon y para el formato de la vista Kindle, que el motor no pinta por diseño (`renderActive`);
    - interaction-matrix rehacía el texto de búsqueda sin la editorial; el índice v2 (#2744) ya no trae `search`.
  - Arreglo en el commit 2: vuelta a `/recomendaciones/` antes de cambiar el hash, la gemela con su ruta, el recuento de etiquetas como el motor y `catalogueRules.searchSource` compartido; el contrato lo vigila.
  - Reproducido y verificado en local con el proxy: random-walk en verde con las semillas 597338663 (la que fallaba) y 580110948.

## Continuación (23/12 noche, tras el atasco de la sesión anterior)

- #2781 se fusionó solo con su primer commit (auto-merge en el acto). Los commits 2 a 4 se quedaron en la rama. Run 51402850799 (b6bb0f6), ya con ellos: pasan los cinco del encargo (paridad 432 consultas, fuzz, paginación estática, random-walk, interaction-matrix) y siguen 8 rojos.
- Rama nueva `fix/qa-catalogo-rojo-2-2026-12-23`, creada desde main con el resto de #2781 y los 8 arreglos (PR en la salida de la sesión).
- Decisión con datos: 6 son QA viejos del rediseño y 2 son fallos de la web.
  - type-selector, mobile-discovery y user-profiles usaban `grupo`/`genero`, que ahora están fuera de escena. Pasan a usar `visibleFacet`/`cardFacetValues` (`tipo`/`gen`). «Solo mostrar» es la raíz de la cascada (#2701: elegir uno deja solo ese). Con solo rutas no se pinta «Eliminar filtros»: se quitan en la cascada.
  - filter-matrix: la cascada se pinta un fotograma después (`data-facets-pending`). Además, los «Quitar «X» · N libros» del aviso de cero resultados contaban como etiquetas.
  - intake: H1 único (`book_headings`, « · editorial»), botón principal frente a los del comparador de ediciones, y el sello con tarjetas (`ul.catalogue-grid`, #2779). commerce: la ficha de autor, con tarjetas.
  - reading-catalogue-browser: con letra al 200 %, el autor de la tarjeta se corta con puntos suspensivos (diseño #2779), lo que no es desbordamiento.
  - guia-web: orden de la portada (#2719), «Próximamente, Kindle y audiolibros» (#2577) y «Busca en este género» (#2601).
  - **Web**: `assets/reading-catalogue.js`. Las opciones de las rutas sin libros salían en la primera pintura y desaparecían al cargar; ahora nacen ocultas. `assets/guia-web.js`: el paso «Solo mostrar» decía «se suman», lo que es falso desde la cascada.
- Verificado en local con el proxy (`C:/tmp/qa-proxy/proxy.py`, que sirve assets locales y el resto de la web publicada): type-selector y mobile-discovery en PASS; user-profiles sección a sección (estable, tipo, solo, perfiles y botones en OK cuando la máquina no agota `page.goto`). ESLint OK; pytest: los 4 de la norma, reglas única y panel (59 OK), y guía y salida QA (10 OK).
- No verificado en local: commerce (necesita el catálogo construido), filter-matrix e intake completo (`page.goto` agota 30 s con la máquina cargada). `puerta_previa.py` (31 contratos) murió sin salida. Todo eso lo cubre el run de la rama.
- Run 1 de la rama nueva, 51443432676: «Validate» se saltó porque antes cayó «Browser QA» (`qa/recommendations-browser.mjs`: «hub: título pequeño aprobado»). Ese QA esperaba el h1 del catálogo en versalitas de 16 px, y #2774 («un solo estilo de título», aprobado por David) lo cambió. Es otro rojo oculto en main, tapado porque «Validate» caía antes. Ahora comprueba el estilo único (Manrope 800, la escala `--titulo-h1` leída de la hoja, azul único). Run 2 despachado.

## Continuación 2 (23/12, 22:50, tras el segundo atasco)

- La sesión anterior no estaba colgada en CI: esperaba el run en segundo plano y el vigilante la cortó. #2824 se fusionó a las 21:34 sin el commit del h1 (bd4bcab), que se empujó después.
- Run 51444860291 (bd4bcab, rama anterior): «Browser QA and screenshots» pasa. «Validate reading catalogue…» seguía en marcha a las 22:00 UTC (en el último verde tardó unos 17 min).
- Rama nueva `fix/qa-catalogo-rojo-3-2026-12-23`, creada desde main (14c94d4, ya con #2823 «8 grupos fijos + cascada alfabética») más el cherry-pick del h1: PR https://github.com/davidpd89/web-escritor/pull/2829, con auto-merge. QA despachado sobre la rama: https://github.com/davidpd89/web-escritor/actions/runs/51448121280.
- Puerta local: los 4 tests de la norma (54 OK) y `puerta_previa.py` en verde (5 contratos). Último «Contratos en main tras fusionar»: success.
- Pendiente: veredicto de 51448121280. Es el primero con #2823 (cambia la cascada de facetas), que puede volver a mover los QA de la cascada. Si sale rojo, va en una tarea nueva.
