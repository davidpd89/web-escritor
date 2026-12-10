# Sesión noche 09→10/12/2026 (David duerme; autónomo)

Encargo: todo lo pendiente (N1–N10 en PENDIENTES.md), 2 rondas GPT por tarea, no parar.

## Fusionado (comprobado en GitHub)

- #2035 géneros: la ficción sale de Ensayo y el teatro va con la poesía.
- #2036 portada con selector «¿Qué buscas?» (N1).
- #2037 guía v6.
- #2040: Atlas en español, lugares en las fichas de autor y radar de convocatorias nuevas (Convoca y BDNS).
- #2030 D5: faceta de emoción.
- #2042 editoriales homogéneas (N6). Incluye `facet_group` sin valores repetidos.
- #2043 lote:
  - menús por territorios (N2/N9);
  - Telegram por género (N10);
  - radar con niveles, BOE y reverificación con PDF;
  - autores en los lugares del Atlas (N7).

## Abierto (estado a las 05:15 Madrid)

- #2047 Novedades · 7 días (N4):
  - regeneración verde;
  - Sonar: comparador explícito en los `sort` de la QA (34f4f0f6ec0).
- #2048 ficha de autor:
  - próximas ediciones, recuento por obras y botón de Amazon;
  - su regeneración 48464978688 cayó por el fallo de abajo; relanzar cuando se fusione #2049.
- #2049 QA del menú de editoriales y **arreglo de la carga** (058b1a5d18d):
  - vigilante `esperar_requeridos --fusionar` en marcha.
- #2050: cobertura del radar con reloj fijo.
- #2051 promotor del radar:
  - alta automática solo si la convocatoria está confirmada en su página oficial: año, rol de la fecha (descarta el fallo y la ceremonia), anulación, cuota (cualquier importe) y título por palabra completa;
  - fallos aislados por candidata;
  - escritura atómica;
  - ensayo con los datos de main: 46 altas y 128 descartes, sin pérdidas.
- #2052: reloj del radar (bot).

## Carga nocturna caída (48438918770): causa y arreglo

- **Síntoma:** `build-reading-catalogue.py --check` daba «recomendaciones/autores/index.html desactualizado» nada más escribirlo. Era el mismo rojo que content-indexes en #2049 y que la regeneración de #2048.
- **Causa:** en el filtro «Grupo editorial» están «Grupo Anaya» y «GRUPO ANAYA», con el mismo slug y el mismo casefold.
  - El orden empataba y decidía el set, que sigue `PYTHONHASHSEED`.
  - La deduplicación de #2042 se quedaba con el primero, así que cada proceso pintaba un rótulo distinto.
- **Reproducido en local:** con las semillas 1 y 2 salen hashes distintos. La única diferencia es `<span>Grupo Anaya</span>`.
- **Arreglo de clase:**
  - un rótulo fijo por slug (la variante que no va en mayúsculas) y desempate total;
  - test `tests/test_reading_catalogue_determinismo.py` con seis semillas: con main salen 3 variantes y con el arreglo, una;
  - lección `render-no-depende-de-semilla-hash`.
- **Pendiente:** cuando se fusione #2049, lanzar la carga (`gh workflow run reading-catalogue-sync.yml --ref main`) y relanzar la regeneración de #2048.

## Listo en local, sin PR (tope de 2 PR de producto)

- **Guía por zonas v7 (N3):** `.worktrees/guias2`.
  - 42 ok contra producción.
  - Falta: rebase con las versiones de assets actuales y PR.
- **Atlas:** `.worktrees/atlas3`, feat/atlas-libros-y-webs.

## Pendiente

- Ver PENDIENTES.md, sección «Encargo nocturno 09→10/12».
- Cargas en cola con código viejo (e22bf11e8: 48469931320, 48463772124, 48463121677, 48455706590): un dispatch corre con
  el commit del momento en que se lanzó, así que fallarían igual. Cancelarlas al fusionar #2049 y lanzar una nueva.

## Rojos de main investigados (05:30)

- **Navigation round trips** (run 48449558366): a 390 px el pie no tenía Novedades, Géneros ni Emociones (las añadió
  #2043 solo al menú). Arreglo en **#2054**: las tres al pie «Leer y recursos» + contrato en
  `tests/test-navigation-footer-registry-groups.py` (toda entrada del menú del catálogo tiene enlace en el pie).
- **Post-deploy deep audit** (run 48454724894): `missing /premios`, porque Pagefind indexa la URL del fichero
  (`/premios.html`). Arreglo de origen en **#2054**: `build-pagefind-index.py` inyecta `public_url` del registro y
  el asistente y la QA lo usan (assistant.js v=4). Tests `tests/test_pagefind_public_url.py` (4, pasan en local).
- #2044 (autorreparación) solo normalizaba la QA con `new Function` (Sonar S1523): cerrada apuntando a #2054.
- Guía v7 (`.worktrees/guias2`, ac4742d686d) ya al día con main (v1-shell 46, guia-web 7); falta PR por el tope.
- Telegram/Discord: las invitaciones por canal de Discord las tiene que crear David.

## Alarma 04:03-05:30 (sesión de alarmas de la carga)

- Causa raíz de las cargas 48438918770 y 48451650057 (`Catálogo desactualizado: recomendaciones/autores/index.html`):
  rótulo «GRUPO ANAYA»/«Grupo Anaya» elegido por orden de set, distinto entre el proceso del build y el del --check.
  La otra sesión lo arregla en #2049 (render_author_filters); esta, en **#2053** por la clase (facet_group en los dos
  builders + PYTHONHASHSEED=0 en la cadena de materializar), sin solaparse: `git merge-tree` limpio.
- Rojos de «Recommendations browser QA» en main (run 48464192702), metidos en #2053 para una sola CI:
  - reading-intake-browser: «La ficha enlaza a la página de su editorial» (desde #2042 siempre /recomendaciones/editoriales/).
  - reading-commerce-browser: menú del hub tras #2043 (Novedades de la semana, Géneros, Por emociones; sin Concursos).
  - reflow F.2 (también rojo en #2050): napoleon-hill a 320 px con texto al 200 %, overflow=18 por «Www.bnpublishing.com»;
    `overflow-wrap:break-word` heredado en `.reading-catalogue` (reading-catalogue.css v66).
- Sobre las cargas en cola: tras follow_main el árbol es el main del momento y los builders corren como subprocesos
  desde disco, así que una carga que llegue a assemble después de fusionar el arreglo usa el código nuevo; si alguna
  cae igual, relanzar en vez de esperar.

## Alarma 06:03

- #2053 la cerró la otra sesión por duplicar a #2049. Los dos arreglos de QA que #2049 no lleva van en **#2057**
  (fix/qa-intake-commerce-menu, auto-merge), sin CSS para no chocar con la subida de reading-catalogue.css de #2049.
- Resultado de la noche: ninguna carga llegó a abrir PR de datos. Las tres caídas por el rótulo de autores agotaron
  MAX_FALLIDOS=3 y a partir de las 06:00 noche.py ya no carga por reloj ni reintento. Última PR de datos: #2013 (09/12).
- Plan: cuando #2049 entre en main, carga manual real (`motivo=manual`, sin dry_run): noche.py la deja cargar a
  cualquier hora («una carga manual carga siempre»).
- Perplexity: el bucle de textos se paró solo (cupo gratuito agotado y EPIPE). Meta sigue en marcha.

## Alarma 07:03 (cierre)

Comprobado:
- Esta noche no entró ningún libro por reloj: las cargas 48438918770, 48451650057 y 48447680442 cayeron en el
  `--check` de recomendaciones/autores/index.html (rótulo de grupo editorial según PYTHONHASHSEED); con 3 fallidas
  noche.py dejó de reintentar y a las 06:00 pasó a «de día». Las de las 04:10 y 04:28 terminaron en verde sin PR de datos.
- #2049 (otra sesión) con el arreglo de raíz está fusionada en main.
- Carga manual real 48479744267 despachada a las 06:28, justo tras fusionar #2049.
- #2057: además del enlace a la editorial y el menú del hub, la prueba de la ficha del sello contaba los libros de
  «Próximos lanzamientos» y «Novedades» (misma clase); acotada a la sección paginada del catálogo.

Pendiente (no comprobado):
- Que la carga 48479744267 termine y su PR de datos se fusione.
- CI verde de #2057 tras el update-branch.
- npm supply-chain watch (css-what < 8.1.0), fuera de la carga; ver PENDIENTES.

## Cierre (06:00 Madrid)

- **#2049 fusionada** (78b3e667c). Además del rótulo por semilla, trae el arreglo del **reflow rojo en main** desde
  #2042: los hitos (`.catalogue-milestones > li`) de la ficha de autor con foto desbordaban a 320 px con letra al
  200 % + espaciado WCAG (carmen-laforet, juan-benet, odile-fernandez, sir-arthur-conan-doyle,
  luz-maria-galan-briseno). Causa: elemento de rejilla con `min-width:auto` y palabra larga. Arreglo:
  `min-width:0; overflow-wrap:anywhere` (reading-catalogue.css v=66). Reproducido y verificado con Playwright en local
  (323 px -> 320 px) y en CI (44 verdes).
- Carga con el arreglo en marcha: run 48479744267 (dispatch 05:28, 78b3e667c). Las cargas viejas ya no estaban en cola.
- #2054 actualizada con main (update-branch); auto-merge activo.
- Cerradas por duplicadas: #2053 y #2056 (= #2049), #2055 (= #2054); 14 runs suyos cancelados.
- Revisado: no hay más recorridos de `set` con empate en builders (los restantes solo cuentan o borran).
- Lección del método: el bot de autorreparación y otras sesiones abren PR duplicadas del mismo rojo en minutos
  (#2044, #2053, #2055, #2056). Falta un candado «ya hay PR abierta para este run/causa» antes de abrir otra.

## Continuación (07:10 Madrid, sesión nueva)

Hecho y comprobado:
- **#2058 cerrada por duplicada**: era la misma línea (`ics = radar.build_ics(fresh, clock)`) que #2050; rama borrada,
  sin runs activos.
- **Corrección del cierre anterior: #2032 no se fusiona.** Su cuerpo dice «No fusionar» (revisión del código
  existente, como #1969); se cierra sola.
- **#2050** (reloj del radar): el update-branch dio 422 por conflicto en `config/lecciones.json`; fusionado main a mano
  conservando las dos lecciones (`render-no-depende-de-semilla-hash` y `cobertura-radar-reloj-fijo`), ccc7d3a9f3a.
  `test-radar-drive-coverage.py` y `test_lecciones.py` en verde.
- **#2047** (Novedades · 7 días): main fusionado. El JS queda en v66 (solo lo cambia la rama); el CSS lo cambiaron
  rama y main a v66, así que sube a **v67** (template, build-atlas-pages.py, atlas-literario/index.html,
  TRACKED_ASSETS, hash 9f14e512…). `check_hashes()` vacío. 60043936c42.
- **#2051** (promotor del radar): los 4 avisos MAJOR de Sonar (S8707, ruta de argv) arreglados con `ruta_cli`
  (realpath + commonpath contra el repo, el tempdir y RUNNER_TEMP) en `--data`, `--candidatas` e `--informe`.
  d274b056e7c; su test en verde y una ruta fuera del repo se rechaza.
- **#2059 nueva (candado anti-duplicadas en la autorreparación)**: antes de abrir PR, `night-autorepair.py` compara
  el diff con las PR abiertas que tocan los mismos ficheros (`gh pr diff` solo de esas). Si todos sus ficheros
  están en la otra PR y coinciden al menos la mitad de las líneas de código, no abre PR y espera a esa. Si la ajena
  se queda en rojo, no la cierra; marca el flujo y anota el motivo. Si gh falla, publica como antes. 8 tests con los
  diffs reales de #2058/#2050 + 1 de la PR ajena; 96 verdes en `test_night_autorepair.py`, 30 en
  `test_night_faults`/`test_turno_issues`. Lección `autorreparacion-sin-pr-duplicadas`. Auto-merge activo.
  Abierta por encima del tope de 2 PR de producto porque es un arreglo de proceso que ahorra runners.

Pendiente (no comprobado a las 07:10):
- Carga 48479744267: sigue en `intake` (in_progress). Al terminar en verde: relanzar la regeneración de #2048.
- #2054, #2047, #2048, #2050, #2051, #2059: OPEN/BLOCKED con CI en curso y auto-merge. #2052 (PR automática del
  reloj del radar) sin auto-merge: mirar si #2050 la deja de sobra.
- Guía v7 (.worktrees/guias2) y Atlas (.worktrees/atlas3): sin PR; hay 6 de producto abiertas.

## Después del cierre

- Comprobado: la carga manual 48479744267 terminó en verde y su PR de datos #2060 se fusionó (08:03 UTC) con 716
  ediciones; 5 libros apartados en cuarentena por contratos de datos, sin tumbar el lote.

## Mañana 10/12: encargo D1-D9 de David

Hecho y comprobado:
- **D3 css-what:**
  - Por qué no basta un override: css-what 8.1.0 solo existe como ESM, y css-select 5.2.2, que llega por pa11y-ci > cheerio, lo carga con `require` y pide ^6.1.0.
  - Decisión: aceptar temporalmente los 3 avisos (GHSA-4x64-245j-54h4, GHSA-2xp8-p559-r942 y GHSA-9j36-46c5-8qff) en `data/npm-supply-chain-baseline.json`, con revisión el 29/12.
  - Resultado: `test-npm-supply-chain-baseline.py` en verde (4 avisos coinciden con `npm audit`).
  - PR: **#2065**, con auto-merge.
- **D2 formatos:**
  - Cambio: el Kindle y el audiolibro se vuelven a buscar el día de salida y a las dos semanas (antes solo cada 90 días desde la última búsqueda).
  - Pruebas: 53 tests en verde y lección `formatos-se-buscan-al-salir`.
  - PR: **#2066**, con auto-merge. La prueba real es la siguiente carga.
- **#2048 ficha de autor:** el reflow a 320 px venía del rótulo largo del botón de Amazon. Ahora los rótulos son «Sus libros en Amazon», «Un libro en Amazon» y «Buscar en Amazon», y un test limita su longitud (f14433d8bcd).
- **D6/D7** (rama fix/filtros-catalogo):
  - fecha tecleable;
  - precio solo con «desde» y «hasta», más un aviso si no se elige formato;
  - todo libro con franja de edad, con los rótulos «Público general y adulto» e «Infantil (general)» (bdf20777b6c).

  Sin PR todavía: espera a que entre #2047, que también sube CSS y JS.
- **D8:**
  - Medición sobre producción: ningún libro se queda fuera por tipo, género, formato ni edad.
  - Fallos que quedaban: 19.812 libros en «sin edad», que se arreglan en fix/filtros-catalogo, y 18.257 sin emoción. La emoción sale del catálogo y queda solo en el test (D5).
- **D1:** las invitaciones de Discord por canal ya están creadas en feat/discord-canal-por-genero: los 23 grupos de géneros de Telegram llevan la de su canal. Sin PR: toca build-reading-catalogue.py, igual que #2047.
- **D5/D9 GPT:** ronda 2 hecha (decisiones cerradas en el scratchpad gpt-d5/ronda2.md); ronda 3 en marcha.
- **#2051 fusionada.**

## Tarde 10/12: D5 PR 2 y #2068

- **D5 PR 2** (feat/test-de-lectura, ebf17ef0a40, sobre la PR 1; sin subir):
  - Página /recomendaciones/test-de-lectura/ con el motor del catálogo y la rejilla oculta hasta terminar.
  - La emoción solo ordena: se pide como «preferir» y las coincidencias se marcan, sin descartar libros.
  - El catálogo enlaza al test y a /recomendaciones/emociones/; los enlaces #emocion= migran.
  - La ruta nueva está en el publicador, en ci_content_lane y en las exclusiones de 6 workflows de QA.
  - Comprobado en Chromium local, renderizando las 233 páginas en el scratchpad:
    - el test completo funciona en escritorio y en móvil;
    - 20.390 resultados con 119 marcados por la emoción «Reír»;
    - «Cambiar mis preferencias» reinicia el test;
    - #emocion=<desconocida> lleva al índice de emociones.
  - Arreglado en la prueba: en escritorio la rejilla caía en la columna de la barra lateral oculta y salía un «Ocultar filtros» inútil.
  - Tests: test_reading_quiz_page.py (7) y test_reading_mood_hubs.py (8) en verde. Los de integración, en Actions al abrir la PR.
- **#2068** (Contratos 3/3 en rojo): la franja sintética edad-infantil no está en data/categorias y el test la veía como un tipo desconocido.
  - Arreglo: el test añade las franjas del constructor (674f8503731).
- Error de consola ajeno, ya existente: getStoredAnalyticsConsent is not defined (assets/analytics-consent-banner.js del repo principal).

## Noche 10/12: D4 lista, guías en PR

- **#2071, Guía «?» con pasos por zona** (feat/guia-zonas-v7):
  - Rebase sobre main con un conflicto en asistente/index.html: queda shell v46 + assistant v4.
  - QA de la guía (guia-web.js local contra producción): rc=0 y todas las páginas ok a 1440 y 390.
  - Auto-merge activado.
- **D4, portada de tres caminos** (feat/portada-destinos, .worktrees/portada-d4, 8175bec576a; sin subir):
  - Va apilada sobre #2071. Lleva guia-web v8 y v1-shell v47 (92 referencias), además de home-portal.css v1.
  - Arreglo visual: `:root.v1:has(.dp-portal)` gana a la hoja editorial y ya no aparece la franja blanca.
  - Pasos de la guía de inicio: «Tú decides», «Mis novelas», «Para escritores», «Tu próxima lectura» y «Más recursos».
  - QA nueva qa/home-map-interaction.mjs, que valida el portal (5 vistas, clic, sin JS, CLS y foco): PASS en local.
  - Test nuevo tests/test-home-portal-contract.py: OK. mw-0080, home-header-navigation y pr95: OK.
  - Retiradas las pruebas de la portada vieja: home-editorial-fallback (QA, workflow y contrato), mw-0083 y el boletín de la portada en newsletter-consent. home-editorial-fallback-qa también sale de data/expertos.json. Ese nombre no era una comprobación obligatoria.
  - check-asset-versions no corre en un worktree ligero (materializar): lo comprueba Actions.
  - Para abrir la PR hacen falta dos cosas: que se fusione #2071 (`git rebase --onto origin/main 625bd3c51f2`) y que la página del test (D5 PR 2) esté publicada, porque la portada la enlaza. Después, regenerar-pr.yml.
- Tope de producto: #2068 + #2071. Atlas espera.
- Cerrado el http.server del 8801. El 8792 (b0b079tha) sigue para D5.

## Noche 10/12 (2): D5 PR 1 abierta

- #2068 fusionada. #2071: Sonar marcaba 2 BLOCKER («not modified in this loop») en qa/guia-web-browser.mjs.
  - Arreglo f8a999e4b46: helper `esperarA(cond)` que lee las variables del callback de page.route. QA de la guía rc=0.
- **#2072, D5 PR 1** (catálogo compacto): rebasada sobre main tras #2068, CSS v69, contrato visual OK. Auto-merge.
  - Incidente: mi resolvedor de rebase partía `viejo=nuevo` por el primer `=` y rompió `?v=` en 3 ficheros
    («/assets/68=reading-catalogue.css?v=69=68»). Corregido en 12ae8f10dd4. Nuevo resolvedor con separador `>>`.
- **D5 PR 2** (feat/test-de-lectura, 14ab8372135): rebasada sobre PR 1, CSS v70 y JS v68 (main ya tenía 67).
  Tests quiz, mood hubs y contrato visual OK; `node --check` OK. Subida sin PR: tope de 2 de producto (#2071, #2072).
- Cerrados el servidor 8792 y el monitor viejo. Monitor nuevo (bpohajl8l) para #2071/#2072.

## Noche 10/12 (3): #2072 fusionada, #2074 abierta

- **#2072 fusionada** (a8b0302d85f en main).
- **#2074, D5 PR 2** (test de lectura): abierta con auto-merge.
  - Fallaban production-focus-contract y static-regression con `KeyError: 'sourceFile'` en build-site-shell.py (ensure_registry).
  - Causa: la entrada nueva `reading-test-de-lectura` del registro no tenía sourceFile.
  - Arreglo 8584555d60f: la entrada ya lleva sourceFile.
  - Clase de fallo: ensure_registry ahora nombra la entrada y los campos que faltan, en vez de dar un KeyError sin contexto.
  - Prueba local: test del quiz OK; ensure_registry sobre el registro real (26 484 entradas) OK.
  - CI relanzada.
- **#2071** (guías): «Comprobaciones del artefacto» fallaba porque 3 páginas A_MANO seguían en v1-shell v45.
  - Son las páginas sparse, ausentes del disco en el worktree ligero.
  - Arreglo fa62b61fa20: sync_ref.py ahora reescribe también en el índice.
  - Resultado: 45 verdes y 3 pendientes.
- **Atlas** (690ada2e3f1) y **Discord** (669dfe10a4d) están rebasadas y subidas, sin PR: el tope de producto está lleno.
  - Atlas tiene que regenerarse con CSS v70 cuando se fusione #2074.
