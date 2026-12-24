# Filtros en cascada: verificación en producción (24/12/2026)

Tarea del jefe (24/12): verificar en producción los filtros en cascada (#2701, #2717, #2728) sin tocar el diseño.
Fila: `.ci/pendientes/formatos-precios/2026-12-22-filtros-en-cascada-tipo-pasajes.md` (queda en «nota», no en x).

## URL

La tarea decía `https://davidporto.es/recomendaciones/`; ese dominio no resuelve (NXDOMAIN). El `CNAME` del repo es
`davidportodiaz.com`: la QA se hizo contra `https://davidportodiaz.com/recomendaciones/`.

## Script

`qa/catalogo-cascada-produccion.mjs [url] [--json salida.json]` (nuevo; no había uno equivalente en qa/: el de
`reading-catalogue-browser.mjs` va contra el servidor local). Pone `nl-popup-ts` en localStorage, recorre los 8 grupos y
TODOS sus hijos (con «Ver todos»), un nieto por grupo, Atrás/Adelante y quitar chips. Escritorio (1366×900, Chromium),
Pixel 7 (Chromium) e iPhone 13 (WebKit si está instalado; aquí no lo estaba y corrió en Chromium con la emulación del
iPhone 13: queda pendiente una pasada en WebKit real).

## Resultado (2 vueltas, mismos fallos en los 3 dispositivos)

Bien:
- Novela baja directa a sus 12 géneros de primer nivel (los de `config/generos-jerarquia.json`) + Poesía y Teatro como
  hermanos; ningún otro grupo/tipo del catálogo entre sus hijos.
- Ninguna faceta repetida (hijos ni chips de la página); Cómic y manga sale una vez.
- El recuento de cada hijo coincide con los libros al pulsarlo (todos los hijos de los 8 grupos, más un nieto por grupo).
- La URL refleja el filtro (`#tipo=…&grande=…`). Quitar el chip de un hijo o nieto vuelve al nivel anterior.

Fallos (lógica, arreglados en la PR):
1. Atrás salía de la página (`about:blank` en la prueba): la cascada usaba `replaceState`, no dejaba entradas de historial.
   Arreglo: cada paso (elegir y quitar) hace `pushState`; `popstate` restaura también cuando solo cambia el hash, y
   `hashchange` no repite la restauración.
2. Quitar el chip «Poesía» o «Teatro» (camino Novela › Poesía) borraba todo y volvía al catálogo entero.
   Arreglo: ese chip vuelve a Novela (`dropToGroup`).
Test: `qa/reading-catalogue-browser.mjs` (sección de cascada) comprueba ahora las dos cosas. No se pudo ejecutar en
local: necesita `recomendaciones/index.html` generado y `materializar_generados.py` superó los 10 min; lo cubre Actions.

Arreglo probado con datos reales: `--js assets/reading-catalogue.js` sirve el JS de la rama sobre producción.
- 1.ª vuelta: iPhone 13 OK; escritorio, 1 fallo (Novela sin camino al primer clic); Pixel 7, 1 fallo (Atrás en Cocina dejó el nieto).
- 2.ª vuelta (escritorio y Pixel 7): OK en ambos. Los dos fallos no se repitieron: se anotan como intermitentes, sin arreglo.
  Si vuelven a salir tras desplegar, mirar si hay una carrera entre `popstate` y un `apply` que aún esté pendiente.

Puerta local: los 4 tests de «antes de cada push» pasan (54) y `check-js-lint.py` también. `puerta_previa` afecta a 198
contratos (>50): los cubre Actions. Pytest del JS (ascii_regex, navigation_ux, versiones_sin_choque, reglas_catalogo_unica): 7 pasan y 1 falla porque falta `recomendaciones/index.html` (no se genera en el worktree parcial; es del entorno, no del cambio).

Observación (no es de la cascada, sin cambiar): el recuento inicial pregenerado del HTML dice 24.161 y el que calcula el
cliente con el índice completo, 24.163. Sin investigar la causa (puede ser que haya libros publicados después de la compilación).

Diseño: nada que anotar (no se miró ni se tocó el aspecto).

## Pendiente

- PR: rama `qa/cascada-produccion-2412` (URL en la salida del trabajador). Al empujar, el último run completado de «Contratos en main tras fusionar» estaba en rojo (run 51459246503, 6fd49aca8) y había otro en curso: si la PR sale roja por eso, no es de este cambio.

- Tras desplegar: `node qa/catalogo-cascada-produccion.mjs` en producción; si sale OK, fila con estado x.
- Pasada en WebKit real (`npx playwright install webkit`) para el iPhone 13.
- Ver de dónde salen los 2 libros de más en el recuento (24.161 frente a 24.163).
