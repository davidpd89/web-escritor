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
- #2016 (datos): CERRADA sin fusionar. Las fotos del delta ya habían entrado en main con #2013; lo único que añadía era el campo de proceso `foto_wikipedia_probada` en 248 fichas, que el contrato de autor rechaza («Campos de autor inválidos» en Construir generados). main guarda los intentos en `data/reading-authors-wikidata.json` (`wikipedia_foto`): 168 de los 248 ya constan y los 80 restantes se reintentan solos en la próxima pasada.
- Quitados los worktrees ya fusionados: diseno, qa-carrusel, qa-gate-catalogo y zona-https.

## D5 emociones: plan con GPT (2 rondas) y PR 1 en local

- Ronda 1: 8 emociones, reglas + LLM, datos primero. Su P0 («el filtro solo cubre la página») era falso: el JS ya
  baja todas las páginas y filtra las ~21.600 tarjetas.
- Ronda 2 (plan cerrado): 7 emociones (reir, emocionarte, miedo, pensar, reconfortar, enamorarte, tension; fuera
  «desconectar»), 0-3 por libro con cita literal de la sinopsis; R2 y R3 a ciegas en chats nuevos y otro orden;
  solo se publica lo que coincide. Emoción habilitada si Jaccard R2/R3 ≥0,80 (miedo ≥0,85) con ≥50 positivos.
  Reglas de lista blanca (humor→reir, terror→miedo solo adultos, romance→enamorarte juvenil/adultos,
  misterio-y-thriller→tension) solo para libros sin sinopsis y si se corroboran (≥30 libros, ≥90 %). Sin R4.
  Rechazadas: fantasía→desconectar, duelo→emocionarte, ensayo→pensar, autoayuda→reconfortar, infantil→reir…
- Hecho (comprobado): rama `feat/d5-moods-datos` (worktree `moods`, commit 9f9b1b9 local, sin PR: espera hueco de
  producto). `config/reading-moods.json`, `scripts/reading-mood-verdicts.py` (reusa el conductor de
  reading-classification-verdicts.py), `tests/test_reading_mood_verdicts.py` (20 pruebas; con las de veredictos
  41 en verde). Sin cambios de web.
- Lote real de prueba (Edge 9263): 50 libros, R2 50/50 y R3 50/50 fichas válidas; 22 emociones en 50 libros
  (mucha abstención, como se quería). Pasada completa lanzada (4.809 con sinopsis, ~194 consultas, varias horas);
  estado en `.worktrees/moods/.local/emociones-veredictos/`, se reanuda con `run`.
- Siguientes PR: PR2 paso del test tras «tipo de libro»; PR3 faceta compartida de filtros (libros y autores a la
  vez); PR4 landings (≤9 indexables). `publicar` escribe `data/reading-mood-verdicts.json` cuando haya emociones
  habilitadas.
- Backlog: gpt-consulta.mjs no pone High al continuar una conversación (exit 2); se usa chat nuevo con contexto.

## Pendiente

- #2014 → al fusionarse: rebase de #2015 sobre main (conservar v=57 y `--update-hashes`). Después D2 (worktree
  `ficha`): rebase, CSS v=58, PR. Nunca más de 2 PR de producto a la vez.
- Hecho: quitados `.worktrees/fotos-autores` y `.worktrees/fotos2`, y sus ramas locales.
- D5: subir PR1 cuando haya hueco; al acabar la pasada, `informe` y `publicar`. D6 (itinerarios «por dónde empezar»), cajón de filtros en móvil.
- Backlog D2: guia-web.js describe aún «Libros parecidos» como «mismo autor o género» (cambiarlo obliga a subir
  v1-shell.js en 18 plantillas: va con la próxima subida de v1-shell); un solo enlace por tarjeta relacionada;
  métricas de cobertura y concentración de recomendaciones; Playwright de «compra en la primera pantalla».
