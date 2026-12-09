# Sesión 09/12 mañana — pendientes del traspaso

## Hecho (comprobado)

- #2003, #2004 y #2005 están en la web real.
- #2008 fusionada (07:55 UTC): el QA de reflujo ya no cuenta los carruseles con overflow-x que caben
  (`.quick-genres`). Con ella, main vuelve a pasar el QA de navegador del catálogo.
- Hueco del QA de navegador en las PR del catálogo (ADR 0003), decidido con GPT en dos rondas (Edge 9263, High).
  Rama `ci/qa-catalogo-en-puerta` (b849f00), con push y sin PR por el tope de 2 PR de producto:
  - `scripts/toca_catalogo.py`: la previa decide el modo `none`, `data` o `full` a partir del diff de la PR.
    Las PR de datos corren solo `reading-catalogue-browser.mjs`; las de código del catálogo corren también la
    paginación, la v2 y el humo de fallo de script. Fuera de una PR, el modo siempre es `full`.
  - Job `catalogo-humo` con `if` según el modo. El agregador exige `success` en `data` y `full`, y solo acepta
    `skipped` con `none`, así que no puede quedar saltado sin motivo.
  - Tests: `tests/test_toca_catalogo.py` (nuevo), `tests/test_gate_espera.py` y `scripts/gate-local.py` (modo
    local `full`) adaptados. Pasan 146 tests de la puerta y sus workflows. Falla 1, por los generados que faltan
    en el worktree ligero; no tiene que ver con este cambio.
- #2009 abierta con auto-merge (`fix/zona-always-https`): el despliegue a Workers enciende «Always Use HTTPS» en la
  zona. Si el token recibe 403, solo avisa de que falta el permiso «Zone Settings: Edit».
- Carga relanzada en main (run 48258657383) para que traslade los datos de #2002, que había caído por el rojo del
  carrusel.
- Referencias de diseño con enlaces comprobados, revisadas con GPT: lista para David en el chat (Casa del Libro,
  Penguin UK, Bookshop.org, Impedimenta, Pagefind y otras).

## Avance 10:00-11:00 Madrid (comprobado)

- Fusionadas #2006, #2008, #2009 y #2010. `curl -I http://davidportodiaz.com/` devuelve 301 (Always HTTPS activo).
- Carga 48258657383: abrió la PR de datos #2013 (79 ficheros) con auto-merge; #2002 cerrada, sustituida.
- #2011 (D1, facetas en cajas): el reflow sitewide caía con 1.891 «clips» y todos eran el recorte a 3 líneas de la
  descripción de la tarjeta, que la propia #2011 introduce. Regla nueva de componente en
  `qa/text-resilience-report-gate.mjs` (`catalogue-card-teaser-clamp`: solo con texto multilínea; un `nowrap`
  sigue fallando) con su test. Repetida contra los artefactos reales de los dos shards: 0 residuales. Commit 11cf825.
- D2 (ficha estilo Penguin) cerrado en local, rama `feat/ficha-libro-d2` (afc1345, apilada sobre D3), con 3 rondas de
  GPT: compra antes de formatos (en 360 px entra en la primera pantalla), «Sobre X» con frases completas de ≤60
  palabras, fuente, licencia y fecha, bloques «Más libros de X» y «Libros parecidos» separados, público explícito,
  tope de 2 por autor contando coautores, desempate por ficha (Knuth XOR crc32) y búsqueda que se amplía 24→96→todo.
  23 tests de relacionados y series pasan; datos reales: 1.710 de 20.552 fichas con «Sobre autor».

## Avance 11:00-13:00 Madrid

- Fusionadas #2011 (D1) y #2013 (datos de la carga).
- #2014 (D3, sagas en orden, CSS v=56) abierta con auto-merge. La serie se toma del paréntesis del título y hacen
  falta 2 libros o más del mismo autor con números distintos. Revisadas a mano 93 series (262 libros).
- #2015 (D4, claridad de la entrada, CSS v=57) abierta con auto-merge:
  - En ≤450 px, un libro por fila: portada a la izquierda y «Comprar» a todo el ancho.
  - Cabecera compacta en ≤600 px.
  - Paginación en móvil: anterior/siguiente y un desplegable «Ir a otra página».
  - Medido en la web real con el CSS cambiado, a 360 px:
    - El primer libro baja de y=943 a y=799.
    - La altura por libro pasa de 820 (cada fila de 2) a 352.
  - A 1440 px no cambia (y=716).
  - El objetivo de y≤680 no se alcanza: la cabecera del sitio y el subnav (que es un arreglo WCAG) ocupan unos 200 px.
- #2016 (datos): delta de fotos de 255 autores, con auto-merge. Si main ya tiene otra foto, se queda la de main.
- Quitados los worktrees ya fusionados: diseno, qa-carrusel, qa-gate-catalogo y zona-https.

## Pendiente

- #2014 → al fusionarse: rebase de #2015 sobre main (conservar v=57 y `--update-hashes`). Después D2 (worktree
  `ficha`): rebase, CSS v=58, PR. Nunca más de 2 PR de producto a la vez.
- #2016 → al fusionarse: quitar `.worktrees/fotos-autores` y `.worktrees/fotos2`.
- D5 (emociones en el test, con rondas de GPT), D6 (itinerarios «por dónde empezar»), cajón de filtros en móvil.
- Backlog D2: guia-web.js describe aún «Libros parecidos» como «mismo autor o género» (cambiarlo obliga a subir
  v1-shell.js en 18 plantillas: va con la próxima subida de v1-shell); un solo enlace por tarjeta relacionada;
  métricas de cobertura y concentración de recomendaciones; Playwright de «compra en la primera pantalla».
