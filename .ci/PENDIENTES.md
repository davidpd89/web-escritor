# Pendientes vivos (web-escritor)

Lista única que sobrevive a los compact: se lee al retomar y se marca al cerrar cada tarea, con su PR o su prueba.
Solo lo abierto. Lo hecho se borra: queda en los informes `.ci/estado-*.md`, `.ci/informe-*.md` y en git.
`[ ]` pendiente · `[~]` en curso/CI. Podada el 07/12: se borraron las viñetas de PR ya fusionadas o cerradas y los
registros de avance y vigilancia del 04-06/12 (copia en el historial de git de este fichero).

## Normas fijas

- Prohibida: no fusionar #1892 (portada, espera a David). #1563, #1744, #1784, #1823, #1880 y #1928 están
  cerradas (08/12); #1563 la sustituye #1967, ya fusionada. Las PR `revision/paquete-*` no se fusionan y se cierran solas.
- #1714 (este informe) se sube solo al cerrar sesión.
- Fusionar no espera a la carga (#1934): auto-merge siempre y `python scripts/esperar_requeridos.py <PR>` (#1935).
  update-branch de una PR a la vez.

## Encargo 11/12: ir poco a poco (manda sobre los encargos de abajo)

Forma de trabajar: una cosa cada vez. Claude propone, David elige, se delega a samuel o portodiaz
(`C:\Users\pblac\ia\ia.ps1`, Claude elige modelo y prompt), avisan con el resultado y David decide el paso siguiente.

**Diseño solo a petición.** La referencia es la web anterior al 09/12 (reversiones #2101 y #2103). Los encargos de
diseño de abajo (D1-D9, N1-N9, «Diseño PR 2», catálogo móvil, portada, menús) quedan CONGELADOS, y sus `[x]` de
diseño ya no están publicados si los revirtió #2101 o #2103. No continuar `feat/compacta-movil` ni otras ramas de
diseño.

En curso (11/12 mediodía, delegado; sin PR ni fusiones; logs en C:/Users/pblac/ia/logs):
- [x] samuel: fallos conocidos (informe .worktrees/ia-fallos/.ci/ia-fallos-2026-12-11.md). Espera a David: PR de fix/parity-preload (revisada); PR de fix/checkpoint-borrados tras /revisar-carga; rehacer chore/quitar-carga-en-curso desde main; borrar fix/isbn-prefijo (ya en main por #1954). Telegram run 48767419509: 1 uncertain:stale-claim, mirar a mano. Refresco de origin/main en bucle.py: cambio local, con el bucle parado.
- [x] samuel: contenido (informe .worktrees/ia-contenido/.ci/ia-contenido-diagnostico-2026-12-11.md). Pendiente: (a) 12/12 tras las 00:05, ver turno de revisión y libros en Instant, medir bloques y palabras; (b) Meta parado desde 10/12 18:23 (Edge 9265 caído), decidir recuperarlo; (c) autores sin parecidos 4,5 % -> 21 % con Instant; (d) rama data/fotos-autores-2026-12-09 sin fusionar; (e) tarea web-escritor-autorepair salió con 1 a las 11:20, sin mirar; (f) Perplexity: descartar.
- [~] portodiaz (opus): auditoría de Actions solo lectura, .worktrees/ia-ci.
- Codex solo de apoyo. Diseño, monetización y SEO visible: al final.

Norma 11/12 tarde: PR, pruebas, fusión, despliegue, Actions y contenido se hacen sin preguntar; solo diseño/UX se consulta. Perplexity abandonado.
- [~] samuel: publicar parity y checkpoint, fotos de autores, Telegram, autorepair, ramas viejas.
- [~] samuel: pasadas extra en Instant y Meta que se recupere solo.
- [x] portodiaz: auditoría de Actions (.ci/auditoria-actions-2026-12-11.md). Decisión de Claude:
  - **CI CONGELADA hasta el 18/12**: ningún cambio de workflows ni de maquinaria de CI salvo revertir o poner en verde un rojo real. Incluye la «Arquitectura de CI» de abajo.
  - [ ] 18/12: repetir la medida (scripts en .ci/auditoria-actions-2026-12-11/scripts) y comparar.
  - [ ] Después: auditoría de producción solo de noche y fuera de la autorreparación.
  - [ ] Quitar Codex de la autorreparación (46 intentos, 0 PR; gasta cuota): hacerlo cuando samuel acabe con la tarea de Windows, confirmando antes que el 0 no es culpa del script.
  - [ ] Durante la pausa, solo mirar: por qué las PR del radar no llegan a arrancar.

Cola autónoma aprobada por David (11/12), en orden:
1. Actions (pausa hasta el 18/12, luego de uno en uno).
2. Contenido sin intervención y bucles que se recuperan solos.
3. Limpieza de worktrees (disco al 95 %).
4. SEO que no se ve (descubrimiento e indexación): es la palanca para que nos recomienden.
5. Fichas de editorial: en la cola automática detrás de autores (decisión de Claude, 11/12).
6. Cifras semanales: visitas (GSC), clics a Amazon y si las IA nos citan (repetir las 3 preguntas del 08/12).

IA y robots (comprobado 11/12): OAI-SearchBot, ChatGPT-User, PerplexityBot, Claude-SearchBot y Claude-User tienen Allow; el bloqueo no impide que nos recomienden. David quiere que nos recomienden; entrenar solo si sirve. NO se toca robots/Cloudflare (la sección del repo permite además GPTBot, ClaudeBot, Google-Extended y Applebot-Extended, que Cloudflare bloquea arriba).

IDs de Amazon por zona y altas en otras tiendas: APLAZADO por David (11/12) hasta que no queden más mejoras. No insistir.

- [x] Limpieza (11/12): 18 worktrees fuera, +7 GB (35 GB libres). .ci/limpieza-worktrees-2026-12-11.md. Falta decidir sobre los que tienen commits sin subir (mirar cajon, diurna, editoriales).
- [~] portodiaz: SEO que no se ve (.worktrees/ia-ci).

Encargo 11/12 (David aprobó las cuatro):
- [~] 1. Ningún clic perdido: formatos (caso «Sigue adelante», Cisco García, sin Kindle; Audible no mostrado), enlaces con código, enlaces de prueba/suscripción Audible y Kindle Unlimited (lo visible, propuesta para David antes de publicar). samuel, .worktrees/ia-formatos.
- [ ] 2. Novedades a tiempo con portada y texto (tras la 1: mismo código).
- [x] 3. Redes (11/12): publican solas con davidporto-21; arreglado pin del collage 05/12 y reintento de X (RRSS 8dbf9998). Confirmado por David 11/12: bio de Instagram correcta y los collages abren bien en el móvil. Queda David: llevar el arreglo de X al portátil (ENVIAR_ARREGLOS_AL_PORTATIL.bat y 6_TRAER_ARREGLOS.bat). Nuestros: Discord, respuestas con enlace y fijados sin revisar.
- [ ] 4. Calidad de lo publicado, corrigiendo por clase (tras la 1).

- [x] codex (RRSS 7274d075): 9240 daba la sesión por perdida si el editor tardaba >20 s; ahora recarga, reabre y avisa una vez. 9262 (clasificación) dejaba Edge y pestañas abiertas; cerrado. Pendiente: mirar la próxima ejecución real; no hay credenciales de ChatGPT configuradas para el login automático.

Aprobado 11/12 (en cola, tras codex):
- [ ] Avisos ntfy: solo lo que necesite la mano de David, una vez; lo demás se arregla solo.
- [ ] RAM: qué se queda abierto sin hacer nada (no solo ChatGPT).

Visto hoy (11/12):
- [ ] «Content parity — Libros + Manecillas» rojo en main desde #2101 (07:57 UTC; runs 48740647786 y 48758743844):
  `qa/content-parity-manecillas.mjs:94` «portada: preload no es responsive». Causa probable: la reversión se llevó el
  contrato de #2091. Arreglar la prueba, no el aspecto.
- [ ] Telegram, run 48763428992 (11:25 Madrid): `needs_attention`, 87 enviados y 1 en reintento.

Resumen del traspaso (el detalle está en las secciones de abajo):
- [ ] GPT con cuota por tokens: medir calidad y consumo; `fichas-editorial` sigue en High.
- [ ] Bucle de Perplexity (textos) parado: cupo y EPIPE.
- [ ] Contenido automático: alta → texto → foto → clasificación.
- [ ] Arquitectura de CI: Playwright único, un workflow de QA, build compartido e incremental, errores tipificados,
  foto del raw, cargas pequeñas, un mes sin intervención.
- [ ] Backlog de #2005 y gancho pre-push sin instalar.
- [ ] SEO: hubs, puerta de indexación, «libros parecidos», orden de sagas (lo que cambie el aspecto, a petición).
- [ ] Monetización (`.ci/monetizacion/README.md`), afiliados e IDs de Amazon por ubicación (David).
- [ ] README y docs públicas; vídeos de YouTube por zona; asiento de CodeRabbit (David).
- Aparcado: editoriales; portada por bloques (solo inspección).

## Encargo 10/12 tarde: GPT con cuota por tokens (ChatGPT y Codex la comparten)

- [ ] Desde diciembre de 2026, ChatGPT Plus y Codex comparten una cuota medida en tokens.
  - Medium, High y Extra High la gastan, y también Codex en VS Code.
  - Instant no la gasta. La API se factura aparte.
  - Se puede consultar en Configuración → Uso.
  - Fuentes: help.openai.com/en/articles/20001625 y /20001354.
- [x] (10/12) Inventario y modo por proceso hechos en los tres repos:
  - web-escritor: `config/gpt-modos.json` + `scripts/gpt_modo.py` (veredictos en Instant), rama `feat/gpt-modo-por-proceso` fa293848ddf, PR pendiente de cupo.
  - RRSS: `tools/gpt_modos.json` + `chatgpt_consult.power_por_proceso()` (6d26323d, push a integracion/crecimiento-2026-10): respuestas, Reddit, tipos, segunda mano, Vinted, servicios y round_queue en Instantánea; keyword research y ask_chatgpt_rrss en Media; consultas sueltas (`_consulta_gpt_*`, lanzadores de Claude) en Alta por defecto. `power=` explícito manda; `GPT_PROCESO` permite fijarlo para subprocesos.
  - automatizasinhumo: `scripts/gpt/ask.py` (9241) no fija modo; son consultas sueltas, se deja.
- [ ] (histórico) Inventario de procesos con GPT web, con su puerto de Edge, su script y su modo actual. Algunos:
  - textos y fichas: 9261, 9265 y meta_web;
  - veredictos de clasificación: 9262;
  - Vine: 9270;
  - libros: 9240;
  - consultas de Claude: 9263;
  - segunda mano, redes y buzón de recomendaciones.
- [x] (#2080, auto-merge) Asignar un modo a cada proceso: (PR fusionadas, comprobado 10/12 21 h)
  - Instant para las tareas mecánicas y masivas: respuestas en redes, fichas, corregir JSON, búsquedas habituales. Si la calidad baja, Instant con 2–3 pasadas de comprobación en lugar de High.
  - Medium para comparar herramientas.
  - High para arquitectura, investigación técnica y revisión literaria.
  - Extra High solo para diagnosticar CI/CD difícil.
- [x] (#2080, auto-merge) Hacer configurable el selector de modo en los drivers. Ahora gpt-nuevo.mjs y gpt-consulta.mjs fuerzan siempre High. Pasarlo a un parámetro por proceso, con el valor por defecto en config. (PR fusionadas, comprobado 10/12 21 h)
- [ ] Medir antes y después: calidad con Instant+repasos frente a High en una muestra de cada proceso, y consumo en Configuración → Uso.
- Decisión de David (10/12): no dejar High fijo. Ajustar cada proceso según lo que gaste y la calidad que dé.

## Encargo de David 10/12 mañana (no parar con PR/CI en curso; trabajar en paralelo; acelerar lo que esté mal)

- [~] D1 (rama feat/discord-canal-por-genero, 629afea39a8: discord_invite en 23 grupos; PR al fusionarse #2047) Telegram/Discord: crear yo las invitaciones por canal desde el Edge del .bat (puerto con sesión) y
  añadirlas a data/communities.json (`discord_invite` por grupo «temas»; enlaces de Telegram por género).
- [x] D2 (#2066, auto-merge: Kindle/audio se rebuscan el día de salida y +14 d; 3.531 libros ya, 1.696 al salir) Formatos por libro incompletos: «Los fuegos de diciembre» (Sanderson, Nova) muestra tapa dura + Kindle, (PR fusionadas, comprobado 10/12 21 h)
  pero Amazon tiene además audiolibro (13,79 €). Igual «Las aventuras de Cliff Booth». Buscar la causa por clase
  (de dónde salen los formatos en la carga), arreglarla y testear todo el catálogo.
- [x] D3 (css-what: #2065 línea base, auto-merge) Revisar lo que dijo la otra sesión (alarmas 02-07 h): carga 48479744267, #2057, css-what. (PR fusionadas, comprobado 10/12 21 h)
- [x] Memoria (David 10/12 11 h): Edge de Meta 9265 bajo demanda (#2069, auto-merge; entra al reiniciar el bucle 18448), review_app 8765 cerrado. (PR fusionadas, comprobado 10/12 21 h)
  GPT: proyectos de ChatGPT con 403 en 9261/9263 (APIs internas gizmos/pins/models); rondas con SIN_PROYECTO=1 (chat normal).
- [~] D4 (PR #2075 abierta 10/12 sobre main tras #2071; sin auto-merge hasta que se fusione #2074; regenerar-pr lanzado) (ronda 1 hecha: d4-ronda1.md en scratchpad gpt-d5; ronda 2 con rutas reales y paleta real) Portada nueva de verdad: tarjetas creativas e identificativas, cada una con su imagen propia y un diseño
  llamativo. Después, la guía con popups. Cada tarjeta lleva a una «web» por tipo de persona:
  - conocer al autor, con menos menús y todo bien explicado;
  - soy escritor y busco herramientas;
  - busco recomendaciones de libros.
  Cada bloque, con su menú y sus explicaciones. Así se pueden congelar los demás bloques y los tests duran
  menos. El selector actual «¿Qué buscas?» (#2036) NO le gusta. Mínimo 3 rondas GPT con referencias.
- [x] D5 (PR 1 = #2072 FUSIONADA; PR 2 = #2074 auto-merge, CSS v70/JS v68; arreglo sourceFile 8584555d60f) Catálogo más sencillo: (PR fusionadas, comprobado 10/12 21 h)
  - La cabecera «Inicio / Libros recomendados / Catálogo · Libros / Elige tu próxima lectura…» ocupa mucho;
    dejarla compacta sin perder SEO.
  - «¿Qué te apetece leer? Haz el test» y «¿Qué te apetece sentir?» salen del catálogo y pasan a una sección
    propia del test, simple y bien explicada.
- [x] D6 (fusionado en #2068, comprobado 10/12) Filtros:
  - Quitar «Sin edad indicada» y que no quede ningún libro sin clasificar: si queda uno, es un fallo.
  - Precio: quitar las bolitas y dejar solo «desde» y «hasta».
  - Si se pone precio sin formato: aviso visible (rojo o popup) con una explicación corta de que pueden salir
    libros que no encajan.
- [x] D7 (fusionado en #2068) Fecha «publicado hasta»: al escribir 11 12 2026, el 12 no entra y sale 02. Bug de la entrada.
- [x] D8 (medido 10/12: 0 fuera por edad tras D6, formato, género y grupo; la emoción sale del catálogo) Cobertura de filtros: con unos 20.000 libros, todo libro debe poder alcanzarse con los filtros. Medir
  cuántos se quedan fuera de cada filtro y arreglarlo.
- [~] D9 (ronda 1 GPT hecha 10/12 en 9263 con capturas de producción; scratchpad d9/) Diseño visual elegante y coherente:
  - Hoy hay demasiados colores que no encajan (rectángulo azul, colores de categoría, etiquetas básicas).
  - Portadas alineadas como en autores: mismo marco aunque cambie el tamaño, sin hueco blanco arriba.
  - Mínimo 3 rondas GPT de crítica con referencias, para dejar de parecer amateur.

## Encargo nocturno 09→10/12 (David duerme; «no parar»; alarmas 22:05, 03:10, 08:15)

Orden de David. Por tarea: 2 rondas GPT como mínimo (9263, High, chat nuevo), con referencias top revisables y repos
públicos para clonar y adaptar. Tope: 2 PR de producto y 1 de datos abiertas. Si no queda nada: testear y pedir a GPT
casos de prueba y code review.
- [x] N1 Nueva portada (frontal) con botones de elegir: #2036 fusionada 09/12 (selector «¿Qué buscas?»).
- [x] N2 Menús nuevos: territorios (Libros / Escritores / El autor / Comunidad), lote #2043 fusionado 10/12.
- [~] N3 Guías por página que vayan saltando: rama feat/guia-zonas-v7 (.worktrees/guias2, c942e99, revisión GPT r2
  + QA de carga de Driver.js; 42 ok contra producción con GUIA_JS_LOCAL). Falta: rebase tras #2042 con
  guia-web.js v7 / v1-shell v46 + check-asset-versions --update-hashes, y PR.
- [~] N4 Catálogo: géneros #2035 fusionada (ficción ya no cae en Ensayo; teatro con la poesía). Pestaña
  «Novedades · 7 días»: rama feat/novedades-7-dias (.worktrees/novedades7, 66a93ef), PR #2047 abierta (regeneración verde; Sonar arreglado en 34f4f0f6ec0).
- [~] N5 Autores: PR #2048 (próximas ediciones, recuento por obras, botón Amazon); relanzar su regeneración tras #2049.
- [x] N6 (#2042 fusionada 10/12) Editoriales (prioridad última de las fichas): formato homogéneo con libros y autores; quitar «acepta
  manuscritos» y similares; enlazar con Amazon y mostrar su información.
- [~] N7 Atlas: #2040 fusionada (español, lugares en fichas de autor); autores en lugares/rutas en el lote #2043.
  N8 Concursos: radar de descubrimiento (Convoca+BDNS) en #2040; niveles, BOE y reverificación con PDF en #2043.
- [~] N9 Mejorar los menús en general (#2043). N10 Telegram por género en #2043; Discord por género valorado (10/12): el
  CTA de ficha/género ya enlaza el servidor; un enlace al canal del género exige invitaciones por canal creadas en
  Discord (los webhooks no pueden; discord.com/channels/... solo sirve a miembros). Si David crea una invitación por
  canal, añadir `discord_invite` a cada grupo «temas» de data/communities.json y usarla en genre_channel_cta.
- [x] Carga 48438918770 caída (#2049 fusionada; carga nueva 48479744267 en marcha): rótulo de grupo editorial dependiente de PYTHONHASHSEED. Arreglo por clase en #2049
  (058b1a5d18d, test de semillas + lección). Tras fusionarla: lanzar reading-catalogue-sync en main y regenerar #2048.
  Cancelar antes las cargas en cola con e22bf11e8 (48469931320, 48463772124, 48463121677, 48455706590).
- [x] (reflow de hitos de autor arreglado en #2049) Rojos de main «Navigation round trips» y «Post-deploy deep audit» (/premios.html): #2054 (auto-merge). #2044 cerrada. (PR fusionadas, comprobado 10/12 21 h)
- [x] Guía v7: #2071 FUSIONADA 10/12. D4 (portada-d4, 8175bec576a) va apilada encima
  con guía v8/shell v47: `git rebase --onto origin/main f8a999e4b46` al fusionarse #2071 y PR (scratchpad pr_d4.md) cuando esté D5 PR 2. Atlas
  (.worktrees/atlas3): igual.
- [x] Candado anti-duplicadas en la autorreparación: #2059 (auto-merge, 07:00 10/12). Origen: #2058 = #2050. (PR fusionadas, comprobado 10/12 21 h)
- [x] Concursos: #2050 (main fusionado a mano, conflicto de lecciones) y #2051 (Sonar S8707 arreglado con ruta_cli), (PR fusionadas, comprobado 10/12 21 h)
  las dos con auto-merge. #2052 (PR automática del reloj) sin auto-merge: cerrarla si #2050 la deja de sobra.
- [x] #2032 NO se fusiona: lleva «No fusionar» (revisión del código existente, como #1969). El cierre de las 06:00 se
  equivocó al darla por lista.
- [x] #2047: CSS subido a v67 al fusionar main (rama y main estaban en v66 con contenido distinto). (PR fusionadas, comprobado 10/12 21 h)
- [x] (Alarmas de carga 02-07 h) Carga manual 48479744267 en verde; PR de datos **#2060** fusionada 08:03 UTC con
  716 ediciones (5 en cuarentena por contrato: 3 títulos repetidos, 1 lema en mayúsculas, 1 ficha sin texto real).
- [x] #2057 (QA intake + commerce, auto-merge). Tercer arreglo dentro: la ficha del sello tiene «Próximos (PR fusionadas, comprobado 10/12 21 h)
  lanzamientos» y «Novedades» con la misma clase .catalogue-author-books y la prueba sumaba duplicados (51 frente a
  39 en Taurus); ahora cuenta solo section[aria-labelledby="publisher-books"]. update-branch hecho tras #2049
  (content-indexes estaba rojo por correr antes de #2049). CI pendiente.
- [x] (línea base #2065, fusionada) npm supply-chain watch rojo en main (48482733521): 3 avisos moderados nuevos de css-what 6.2.2
  (GHSA-4x64-245j-54h4, GHSA-2xp8-p559-r942, GHSA-9j36-46c5-8qff), arreglo solo en 8.1.0 y css-select pide ^6.1.0.
  Decidir: override a 8.1.0 probando quién usa css-select, o anotarlo en la línea base con su motivo. No afecta a la carga.
- [x] delta_fotos (10/12): las 7 fotos ya estaban en main por #1981; la marca `foto_wikipedia_probada` no la lee ningún script → no se aplica. #2057 fusionada y worktree qa-menu ya quitado.
- [ ] Bucle Perplexity (textos) parado: cupo gratuito agotado (~3 h) y EPIPE; relanzar más tarde. Meta sigue.
- [x] En curso esta tarde: #2029 (reflow, regex de grupo), #2030, cero (`.worktrees/cero`: 5a56ae6 recuento por (PR fusionadas, comprobado 10/12 21 h)
  bloques y anunciado + 273ec41 #novedad=N enorme ya no bloquea el catálogo; falta subir JS v=65 y CSS v=63 y abrir PR),
  despliegue de 9dcbedea4 (producción aún en css v=60/js v=62 a las 18:50 UTC; build en curso).
- Probado esta tarde (exploratorio): hashes manipulados (solo fallaba #novedad enorme, arreglado), teclado en las
  sugerencias (4/4 ok; 38 Tab en escritorio hasta llegar: valorar «Ir a resultados»), medianoche de Madrid con el
  navegador en Los Ángeles (los próximos bajan justo en los libros del día).

## Encargo 09/12 mañana: diseño por referencias (David aprobó; en paralelo con lo demás)

Norma: web homogénea. Cada cambio va a un componente compartido (si autor y libros comparten un filtro, cambian
los dos), sin parches por página. Con GPT poco a poco: cambios controlados, testeados y desplegados. Memoria
`decisiones-diseno-referencias-2026-12-09`.
- [x] D1 (#2011, fusionada) Filtros y estética de Casa del Libro (facetas con recuento) con nuestra paleta. SIN tiempo de lectura:
  basta el número de páginas.
- [x] D2 (#2017), D3 (#2014), D4 (#2015) y D6 (#2021): fusionadas 09/12.
- [~] D5 Catálogo por emociones (Whichbook) y test guiado (BookTrust). Datos fusionados (#2019, #2024: 3.400
  libros, 5 emociones). PR3 faceta compartida #2027 fusionada. PR4 páginas /recomendaciones/emociones/<clave>/
  #2028 (vigilante con --fusionar). PR2 paso de emoción en el test: hecho en `.worktrees/quiz`
  (feat/d5-test-emocion, sin commit), tras el género, «¿Qué te apetece sentir al leer?», sale si ≥20 % de lo que
  queda está clasificado y hay ≥2 emociones con ≥5 libros, recuento en cada opción y nota «Al elegir, se excluyen
  los libros sin emoción clasificada.» (GPT r1+r2). Probado contra el hub publicado: sale en Novela (Tensión · 954),
  se salta en Ensayo (8 %). Falta: subir JS v=64 y CSS v=62 tras fusionar #2026 y abrir la PR.
- [x] Cajón móvil ronda 2: #2026; arreglos de CI subidos: 9fdd0ef (atlas v=61, libro de prueba con 320 páginas), (PR fusionadas, comprobado 10/12 21 h)
  936e975 (la matriz de filtros y el fuzz leen las facetas de la página: la faceta emoción daba falsos rojos; mismo
  commit en #2028) y ac8c307 (presupuesto catalogue-runtime recapturado a 130 KiB: las rondas D de hoy dejaron el
  margen en −674 B).
- [x] (10/12: ya en main por #2029, «reflow solo con sus QA y check-asset-versions una vez por PR») CI: rama `ci/reflow-qa-ajeno` lista (un qa/*.mjs de otra suite ya no lanza el reflow, ~36 min de runner por
  PR; y check-asset-versions deja de repetirse en content-indexes en PR). Abrir PR cuando haya hueco.
- [x] (ya en main, guia-web.js v=8) Guía de la ficha (`assets/guia-web.js`, paso `#related-books`): dice «Más lecturas del mismo autor o del mismo
  género», pero desde D2 el bloque solo trae otros autores con «Comparte «X»». Texto nuevo: «Lecturas de otros
  autores con algo en común; cada una dice qué comparte con esta.» Subir guia-web.js a v=6 arrastra v1-shell.js a
  v=44 en 95 páginas: hacerlo junto al próximo cambio que ya toque v1-shell.
- No: tarjetas de solo portada en el catálogo (la tarjeta lleva información). No: paleta ni tipografía nuevas.

## Encargo de la noche 08→09/12 (David duerme; autónomo; alarmas 3:00 y 8:00)

**Cierre 07:01 Madrid (comprobado):** fusionadas esta noche #1980-#1990, #1992, #1993, #1995-#1997, #1999-#2001,
#2003, #2004 y #2005 (autorreparación de la ingesta). Abiertas: #2002 (datos 09/12, la sustituye el carry de la carga
de reintento 48246540388, que a las 07:01 seguía esperando los contratos de main), #1714 (informe), #1892 (vetada),
#1969 (no se fusiona nunca). **Pendiente:** revisar la PR de datos que abra el carry y que se fusione; aplicar el
delta de fotos de autores (scratchpad `delta_fotos.py aplicar <wt>`, worktree `fotos-autores`).
**Norma de David (09/12):** lo del robots.txt / Content Signals de Cloudflare lo decide solo David; todo lo demás lo
decidimos Claude y GPT sin esperar.

Meta: al levantarse, todo hecho, la web 100 % funcionando y nada pendiente. Si se acaba el trabajo, más rondas GPT.
**06:05 Madrid:** fusionadas también #1996, #1997, #1999 y #2001. Abiertas con auto-merge: #2000 (puerta previa:
verificadores de carcasa + trinquetes de la carpeta), #2002 (datos de la carga, sustituye a #1998), #2003 («Por
dónde empezar» en géneros). Pendiente tras #2002: PR de datos de fotos de autores con el delta guardado
(scratchpad `delta_fotos.py aplicar <wt>`; 255 autores, 7 fotos; worktree `fotos-autores` conservado hasta entonces).
Sin PR por el tope: `feat/llms-por-genero` (.worktrees/llms; cambio de arquitectura, revisar antes).
1. [~] Todas las PR pendientes. Fusionadas: #1980-#1986, #1988, #1989. Abiertas con auto-merge: #1987 (guía +
   Telegram; 01:20 token de fuente canónico, v1-recommendations v5, conflicto de versiones del atlas con main
   resuelto), #1990 (semana; 01:00 ruta de la semana en las exclusiones del carril de contenido). #1892 vetada.
2. [~] Lista de pendientes hecha, desplegada y probada.
   05:40: fusionadas también #1992, #1993, #1995. Abiertas: #1996 (publicación textos; taxonomía registrada),
   #1997 (títulos de vendedor + tildes), #1999 (chips de género, reflow F.2; desbloquea la carga).
3. [~] Carga nocturna vigilada: PR de datos 09/12 #1994 → sustituida por #1998 (main avanzó). #1994 cayó en reflow
   F.2 por el chip «Narrativa contemporánea»; lo arregla #1999. Si #1998 cae igual: update-branch tras #1999.
4. [~] Arreglos de fondo: --sync-refs alcanza builders y plantillas; #clave=valor no es un id; publicador admite la semana.
5. [~] Catálogo: #1989 (familias de color) y #1990 (semana). Ronda GPT r3 completa en la rama local
   feat/ux-r3-p1 (.worktrees/ux-r3; css v52, js v60): buscador dominante, 5 géneros rápidos con su color,
   recuento visible, cabecera móvil baja, «Próximamente» en azul. Se abre como PR al fusionarse #1987 o #1990
   (tope 2 PR de producto).
6. [~] Autores: color por familia e iniciales en #1989; «Empieza aquí» en la primera lectura, en feat/ux-r3-p1.
7. [~] Géneros: color por familia y próximos en #1989.
8. [~] Menús guía siempre + botón «?»: #1987.
9. [~] Textos: bucles Meta y Perplexity (9265), Gemini (429, espera cupo), GPT y Groq x2 activos.
   Perplexity apartaba lotes por el límite gratuito: rama `fix/perplexity-sin-cupo` (.worktrees/pplx-cupo, 5d73c32,
   sin PR por el tope) detecta el aviso, duerme 3 h sin apartar y cierra cookies; probado en real. Corre desde
   C:/GIT/wt-textos-meta (cherry-pick b835acb). Abrir PR cuando haya hueco de producto.
   Arreglo de fondo: `fix/puerta-verificadores-post` (.worktrees/puerta-post): la puerta previa corre los
   verificadores que el ADR 0003 dejó solo tras fusionar (taxonomía de analítica, runtime scoping). Hecho y con push
   (0e685c9): `check-analytics-taxonomy.py --solo-versionados` tarda 0,2 s (antes 868 s); tests OK. PR #2000.
   Hueco nuevo (09/12): la puerta previa no elige los trinquetes que barren todo el repo (p. ej.
   `tests/test_arbol_publicado.py`, `git ls-files` suelto): #2000 cayó en CI por eso. Elegirlos siempre si son baratos.
10. [~] Diseño: familias de color y botón Telegram redondo; repo público de referencia pendiente.
11. [~] ¿Nos recomiendan las IA? Medido con Perplexity: 0/3 preguntas genéricas de lector nos citan; sí al nombrar el
    dominio. Causa probable: el robots.txt GESTIONADO de Cloudflare tapa el del repo; bloquea GPTBot, ClaudeBot,
    CCBot, Google-Extended, Amazonbot, meta-externalagent… y declara Content-Signal search=yes,ai-train=no (sin
    ai-input). Buscadores IA (OAI-SearchBot, ChatGPT-User, PerplexityBot) pasan por `*`. DECISIÓN DE DAVID: añadir
    ai-input=yes y si se permite ai-train (no se ha tocado). Backlog: recomendaciones/llms.txt pesa 12,8 MB y crece →
    índice breve + un llms.txt por género. llms.txt raíz (6 KB) correcto.
12. [x] Bots sin duplicar libros: #1985 fusionada.
13. [~] Botón redondo de Telegram con icono: #1987.

## Encargo 08/12 tarde (David: «encárgate de todo, déjalo hecho, rondas con GPT, sin parches ni bandazos»)

Sesiones web en Edge 9265 (sin extensiones): Meta AI, Perplexity y Gemini logeados (memoria edge-9265-meta-perplexity-gemini).
1. [~] Carga robusta: tandas nocturnas encadenadas con cuarentena, bisección, punto de control y reintento ya
   existen; anoche 7/9 verdes y las 2 rojas (autores) resueltas por #1945, todo verde desde entonces. Ronda GPT 1
   sobre huecos (latido, tandas diurnas pequeñas, medir atraso) → decidir con ADR si algo cambia. Las fichas
   (textos/fotos/clasificación) ya son asíncronas y no bloquean la carga.
2. [~] Textos más rápidos y en paralelo: #1976 (driver Meta web + reservas por libro compartidas entre bucles).
   Al fusionar: reiniciar desde un worktree de main los bucles GPT, Groq x2 y un bucle Meta
   (`--proveedor meta --out C:/GIT/wt-textos-bucle/.local/reading-texts/out --refresh-data`) sin --parte/--desde-final.
   Después: drivers Perplexity y Gemini web en 9265 con el mismo contrato que meta_web.
3. [ ] Contenido 100 % automático (libro nuevo → texto → foto → clasificación, asíncrono, se incorpora poco a poco).
4. [~] Fotos de autores: ejecución real en curso (almacén activo portadas-2: READING_COVERS_STORE_DIR=
   C:/GIT/_repos/portadas-store-2; 225/2576 a las 20:40 Madrid; lenta). Al acabar: flush del almacén + PR de datos
   con identidad bot desde .worktrees/fotos-autores.
   Atraso medido 08/12: mediana 0 días, p90 0, máximo 32; 634 libros en pendiente_datos.
5. [~] SEO: work_id #1978 (hallazgos de Codex arreglados en 954d0a2; w_000046 «La granja» en probable; CI en
   curso; CodeRabbit sin cupo). Después: niveles A/B/C y un piloto noindex pequeño. #1977 y #1979 fusionadas.
6. [~] Portada y UX con GPT: prototipo para David SIN publicar en la web:
   https://claude.ai/artifact/R98phGeQZaNkB8tKUgHswe (10 secciones, datos reales del 08/12). Ronda 2 de GPT
   (crítica) en gpt_ux_r2_resp.md. Los chips de filtros activos ya existían. Falta: David elige; decisiones suyas:
   título → enlace Amazon, ocultar formatos; formato junto al precio en autor/género.
7. [ ] Comprobar la publicación de las 21 h (publish.log) y las revisiones CodeRabbit/Codex de #1969.

## Encargo de la noche 07→08/12 (David, autónomo hasta que se levante; no parar mientras corre una CI)

Mientras una CI corre: preparar la siguiente PR en otro worktree y probarla en local, investigar con GPT (Edge 9263,
solo pestañas propias y cerrarlas), medir. Alarmas 01:45 y 06:50 (Madrid).
1. [~] Cuellos de botella de Actions y despliegues: cuestionar normas, duplicidades, bucles, tests innecesarios.
   Objetivo: un cambio = minutos, no horas. Primero el corte (#1934); después R8, el selector, un único QA de
   navegador, construir una vez y compartir el artefacto, y `cola_fusiones` sin la espera a la carga.
   - #1934 corte FUSIONADO (2c5bb13): lo generado fuera de git, sin congelación ni espera a la carga.
   - [x] #1935: cola sin espera a la carga, `esperar_requeridos.py`, puerta previa a 5 min. Auto-merge. (PR fusionadas, comprobado 10/12 21 h)
   - [ ] Siguiente: construir una vez por PR y compartir el artefacto entre jobs; un único QA de navegador.
2. [~] PR pendientes. Fusionadas: #1925, #1920, #1914, #1923, #1902, #1931, #1934. #1859 cerrada → #1936 (SEO sin
   .html, con ?v= de páginas a mano y QA de navegación materializando). #1924 (ADR método, lecciones y guarda
   al día con el corte). Las tres con auto-merge. #1928 (paquete-19) verde: pendiente de que David diga si se
   fusiona (misma serie que #1880/#1823, vetadas).
3. [ ] Esta lista entera, de forma autónoma.
4. [~] Vigilar la carga nocturna (run 47879550868 terminó en success; #1933 fusionada; cron 00:17 UTC) y arreglar sus fallos.
5. [ ] SEO del catálogo: el mejor posicionamiento e información de cada libro, para que quien busque un libro (en
   Google o en IA) acabe recomendado por la web. Luego lo mismo con los autores.
   Plan GPT (scratchpad gpt_seo_resp.md): título limpio en title/h1/JSON-LD; calidad A/B/C con noindex en C;
   libros parecidos con motivos; enlazado interno autor/género/sello; work_id que agrupe ediciones; meta
   descripciones propias; sitemaps por calidad; JSON-LD con @id estable.
6. [ ] Textos más rápidos: GPT se atasca; probar Meta (con sesión en el puerto de Vinted) y Gemini como alternativa o en paralelo.
7. [ ] Fotos de autores que faltan: solo fuentes legítimas (Wikidata/Commons, Creators API dentro de sus términos,
   prensa de las editoriales). Decírselo a David en el informe.
8. [ ] Diseño de la nueva página de inicio: buscar ideas y hacer un diseño para que David lo pruebe (#1892 no se fusiona).
9. [ ] Revisión de diseño y UX de la web; batería de filtros (¿funcionan, buena UX, falta algo?); botones e
   información al día; géneros sin bugs; precios y formatos al día.
Todo apoyado en GPT (High, con búsqueda web), consumiendo poco y adoptando lo que ya existe.

## P0 — Método de trabajo (pedido por David 07/12)

- [x] #1924 método que se cumple solo (ADR 0001): `config/lecciones.json` + `tests/test_lecciones.py`, hooks (PR fusionadas, comprobado 10/12 21 h)
  `scripts/agente/guarda.py` (PreToolUse) e `inicio.py` (SessionStart), skills causa-raiz / cambio-arquitectura /
  integrar-lote, plantilla de PR. Al fusionar: los hooks valen en sesiones abiertas en un checkout en main (el
  principal sigue en una rama vieja: abrir las sesiones desde un worktree de main o actualizarlo cuando David diga).
- [x] Métricas del método en `consumo_actions.py` (#1924, sección «Método»). Base 07/12 (24 h): 17/53 PR con la (PR fusionadas, comprobado 10/12 21 h)
  puerta roja (32 %), 29 runs relanzados, main 0 h rojo. Repetir semanal con `--dias 7`.
- [x] Fusión automática (07/12, #1924): auto-merge nativo + etiqueta `congelada-con-auto-merge` en las PR congeladas (PR fusionadas, comprobado 10/12 21 h)
  aptas (descongelar las fusiona solas al acabar la carga) + job `sonar` en la puerta (no entra nada UNSTABLE por
  Sonar). Mergify descartado por ahora (ADR 0001). Etiquetadas #1920 y #1923. Tras la carga: `gh pr merge N --auto
  --squash` en #1925, #1914 y #1924 (cuando su Sonar esté en OK). Valorar si parity/pa11y deben bloquear también.
- [ ] Equilibrio, no «nada manual» total (David 07/12): automatizar lo repetitivo y dejar soporte manual para lo
  raro. Lista corta de lo que hoy se repite a mano (fusionar tras la carga → hecho con auto-merge; informe de cierre;
  regenerar-pr tras fusionar datos) y automatizar solo esas, una a una.
- [~] Reglas de CI que bloquean (veredicto GPT 07/12, R1-R9; detalle en `.ci/sesion-2026-12-07-reglas-ci.md`):
  - [~] R3 puerta previa local, #1931 con auto-merge. Tras fusionar: `python scripts/puerta_previa.py --instalar` en
    cada worktree de trabajo.
  - [x] R1 resuelto de raíz (07/12, David: «cuestionar el pasado»): no se aparca, se quita lo que obligaba a aparcar.
    La PR del corte (rama `feat/corte-html`) elimina la congelación de main y el job «Espera a la carga».
  - [-] R8 rojos heredados: main-contratos publica un JSON de fallos por SHA y la puerta compara base y candidato
    por firma de fallo (un rojo que ya está en main = aviso, no bloqueo). APLAZADO 10/12 por datos: main-contratos
    rojo 8 veces del 25/11 al 10/12, todas 03-06/12, y 66 verdes seguidos desde el 07/12 (autorreparación +
    main-contratos lo cubren). Rebajar a aviso arriesga tapar regresiones reales. Reabrir si hay ≥3 rojos de
    main-contratos en 7 días; la base ya existe (`main_verde.gh_firmas` lee los `FALLA:` de cada run).
  - [x] Modo sombra del selector, medido a posteriori (10/12) en vez de 30-50 PR en la CI: 26 rojos reales de
    «Contratos Python» (03-10/12): la selección de `puerta_previa.elegir` cubría 58/66 contratos fallidos. Los
    8 que faltan son todos de PR con >100 ficheros (#1920, #1987, #2075, #2076), donde `gh pr list --json files`
    corta en 100: artefacto de la medida; en las 22 con lista completa, 100 %. Coste: elige ~130-540 de 856
    contratos (mediana ~250; los VERIFICADORES_TRAS_FUSIONAR pesan). Script: scratchpad d9/sombra.py (copiar a
    scripts/ si se repite).
  - [ ] R4: un único gate agregador y el resto por impacto (selección de puerta_previa en la CI). Recall
    demostrado arriba; ahorro esperado ~40-70 % de contratos por PR. Cambio de arquitectura: ADR + rondas GPT.
    Prioridad baja (10/12): los contratos son 3 jobs de 8-12 min (~31 min-runner por PR, run 48563399101); el
    camino crítico lo marca reflow (~14 min tras #2077). Ganancia ~15 min-runner/PR a cambio de más rojos en main.
  - [ ] R2 `sync_registries.py --fix/--check`; R7 regenerar en local antes del push; R9 agrupar pushes.
- [x] (hecho: #1923 fusionada 07/12, lección ya automatica) Al fusionar #1923: lección `listas-a-mano-vs-ruleset` a `automatica` (control `tests/test_radar_required_jobs_ruleset.py`).

## En curso (07/12)

- [x] #1925 sin carga de día: el cron de las 03:17 UTC arrancó a las 10:33 (run 47801334437) y congeló las PR toda la (PR fusionadas, comprobado 10/12 21 h)
  tarde. `noche.de_dia`: ni cron, ni respaldo, ni autorreparación cargan de 06 a 22 h en Madrid; un despacho tardío
  tiene 1 h de margen; manual siempre. Fusionar tras la carga (lección `carga-diurna-por-cron-retrasado` en #1924).

- [x] #1920 lote de 13 PR de CI (#1913 #1917 #1918 #1895 #1898 #1906 #1907 #1908 #1909 #1897 #1899 #1901 #1904). (PR fusionadas, comprobado 10/12 21 h)
  Si falla: bisecar por PR de origen (un merge por PR en el historial del lote).
- [~] Tras #1920: `regenerar-pr -f pr=1902 -f rederivar_catalogo=true` (#1902 textos necesita el arreglo de #1913),
  luego #1859 (URL sin .html; arreglo de release-readiness subido 07/12, falta regenerar-pr), #1914 (atlas), #1923.
- [~] Medir tiempos de CI antes/después con las 20 próximas PR que no toquen `ci_plan.py` (objetivo: 6 PR en < 1,5 h).
  Antes de #1885: reloj mediana 41,8 min, runner 80 min por PR.
- [x] Workers sin script (#1916, desplegado 08:38 UTC 07/12): `dp-*` pasaron de ~5-20 k/h a 0 desde las 09 UTC; la web (PR fusionadas, comprobado 10/12 21 h)
  responde 200/404 bien. Queda el aviso ntfy al 80 % (#1904, en el lote #1920). Medir por horas: `pulso.invocaciones_workers` con
  `datetime_geq` y la dimensión `datetimeHour` (desde un worktree, `AUTOREPAIR_REPO=C:/GIT/web-escritor`). Protocolo:
  `docs/workers-cupo-protocolo.md`.

## Actions: tiempos y consumo

- [~] `test_biseccion_carga.SondaConPaginasTest`: pasa en local sobre el lote (22/22); confirmar en la CI de #1920.
- [ ] Coordinador único de Playwright (build una vez, shards con blob reporter + merge-reports); servidor Chromium
  compartido; build --check por hashes de blob; quitar navegador donde no hace falta JS; `ubuntu-slim` en jobs ligeros.
- [ ] Un único workflow de QA de navegador con `plan` y los contextos obligatorios como jobs (saltados = verdes).
- [ ] Build único compartido entre jobs (artifact); consolidar las PR nocturnas de datos.
- [x] QA de main en orquestador único (ADR 0004): P1a, la sombra, fusionada en #1968 (08/12; primer run en e9ca33a9). P1b, el corte, cuando los (PR fusionadas, comprobado 10/12 21 h)
  artefactos `main-qa-sombra` lleven varios días sin «cobertura perdida». El corte sigue los requisitos del ADR
  (base certificada, HTML por artefacto, carriles en el llamador, revisión completa cada 24 h, piloto con 4 suites).
- [ ] Merge Queue: solo en organización (decidido no trasladar); los lotes `lote/*` hacen ese papel.
- [x] Backlog menor: `sync_refs`/REF_RE ven ya `/script.js?v=` raíz (rama fix/versiones-assets-raiz, 08/12; lote #1942).

## Repo y build

Decisiones delegadas por David (07/12): HTML fuera de git, carga nocturna y CI las decido yo tras varias
rondas GPT, con ADR en `docs/decisiones/` (opciones, pros/contras, riesgos, reversibilidad, prueba), y las aplico.

- [~] HTML generado fuera de git (ADR 0002, condición previa retirada el 07/12). PR del corte desde la rama
  `feat/corte-html`, que hace cuatro cosas:
  - `git rm --cached` de ~23 000 generados y `.gitignore` (A_MANO y el registro/mapa siguen en git);
  - fuera la congelación de main y «Espera a la carga»;
  - caché de materializar con el día de Madrid;
  - +10 min en los jobs que materializan.
  Fusionar solo fuera de una carga. Después:
  - devolver a lista las PR con la etiqueta `congelada-por-carga` (#1924, #1859; #1892 y #1563 no se tocan);
  - observar 7 noches: rutas, sitemap, RSS de Pinterest, Telegram, radar.
  filter-repo solo después, en una copia y con decisión aparte.
- [ ] Construir una vez por PR y compartir el artefacto entre jobs (hoy cada job con caché fría reconstruye).
- [x] `cola_fusiones.py` sin espera a la carga: en #1935. Limpieza de carga_en_curso (script, tests, guarda.py, (PR fusionadas, comprobado 10/12 21 h)
  inicio.py, skills; lección en `prohibido_en_instrucciones`) en la rama `chore/quitar-carga-en-curso`, sin PR:
  abrirla cuando haya hueco. Lleva también `lote_union.py` con aviso de `?v=` desfasado (lote del 08/12: atlas en
  css v=46 con 47 declarado, content-indexes rojo).
- [x] (10/12: los 10 restantes se conservan como herramientas; scan-radar ya fuera) Scripts huérfanos (08/12): 15 candidatos sin referencias, todos herramientas manuales (assets de manecillas,
  audio, radar, openai, instaladores de tareas). No se borra nada sin decidir uno a uno.
  - (10/12, recalculado sobre main: 10) Conservar como herramientas manuales: build-al-otro-lado-social-card,
    build-community-avatars, build-manecillas-{campaign-assets,hero-bg,mockup}, install-telegram-guardian-task.ps1,
    build-reading-audio, enrich-amazon-author-ids.mjs, verify-amazon-author-ids. Candidato a borrar:
    scan-radar-sources.py (radar apagado; 10/12: ya no está en main, hecho); va en la próxima PR de limpieza, no merece PR propia.
    Script: scratchpad `huerfanos.py <repo>`.
- [x] Paridad de filtros en páginas profundas: causa = refresh (pageshow/60 s) entre location.hash y hashchange reescribía la página; arreglo restoredHash + regresión en la QA (rama fix/catalogo-hash-carrera, 08/12; lote #1942).
- [ ] Build incremental / capas inmutables («congelar lo viejo, entra lo nuevo»).

## Carga y robustez

- [ ] P0 GPT: errores globales tipificados, foto inmutable del raw. Carga con latido + reanudación en vez de topes.
- [ ] Cargas pequeñas y frecuentes en vez de una de 3 h (lotes que fallan aislados).
- [ ] Un mes estable sin intervención: inyección de fallos y contrato de estabilidad diario.
- [~] Backlog r25: borrados de rutas enteras fuera del checkpoint. 08 (10/12): rama `fix/checkpoint-borrados`
  (38d6c4628a9, test que reproduce; cuerpo en scratchpad d9/pr_checkpoint.md), PR cuando haya hueco. 09 ya en
  main (`check=True`). 10 descartado: comprobar la autoría al reanudar una PR verde atascaría la carga por un
  commit humano en la rama de datos (06/12) sin reducir riesgo, porque la PR ya está verde.
- [ ] Backlog (#2005, CodeRabbit Minor): ficha generic/Planeta aplazada que al releerse trae otro ISBN conserva
  el `isbn13` viejo en estado y ruta de portada (`reading_intake_pipeline.py` ~726). Improbable.
- [ ] (09/12) QA navegador del catálogo solo corre tras fusionar (ADR 0003): #1992 rompió
  `catalogue-mobile-discovery` a 320 px y main/carga estuvieron rojos 02:00-06:45 (#2002 cayó, reintento
  48246540388). Propuesta: que un cambio en `assets/reading-catalogue.*` o en la plantilla del catálogo corra en
  la PR solo los QA de presupuesto de maquetación (mobile-discovery), que son baratos; o un aviso ntfy de main
  en rojo en ese workflow. Toca ADR 0003 → decidir con GPT/David.

## Contenido

- [ ] 100 % automatizado: alta → texto → foto → clasificación; enlazar los bucles de textos a la carga nocturna.
- [x] (hecho en #1848: solo data/ + regenerar-pr en Actions, 25-35 min el 10/12) Textos fase 1: `_publish_once` abre la PR solo con data/ y despacha regenerar-pr (medir antes una regeneración
  de catálogo entero, >75 min en #1846).
- [x] Ficha en móvil: portada pequeña junto al título, H1 de 660 a 338 px (rama ux/ficha-movil-compacta, 08/12; lote #1942).
- [x] Títulos con coletilla de categoría Amazon («(Castellano - A PARTIR DE 3 AÑOS - MANIPULATIVOS ...)», «(NARRATIVA (NOVELA))»): display_title los quita (51 fichas; rama seo/titulo-limpio-ficha, 08/12).
- [x] Ficha de autor en móvil: foto pequeña junto al nombre (libros de 852 a 744 px; misma rama, 08/12).
- [x] Buscador: palabras en cualquier orden («allende isabel» daba 0) y solo espacios = vacío (rama
  fix/catalogo-hash-carrera, 08/12). Prefijo de ISBN con guiones: rama fix/isbn-prefijo apilada sobre el lote (PR tras #1942).
- [ ] Gancho pre-push de la puerta previa sin instalar en este clon (#1940 llegó roja a Actions por
  test-ci-content-lane). No instalar a ciegas: los push del bucle de textos pasarían por él; decidir con David.
- [x] Batería de filtros y buscador contra producción (08/12): 5 suites de catálogo PASS (matriz de 168 combinaciones, fuzz, vacío, reset, visibles); autores: 97 facetas con resultados y la recarga conserva el estado (scratchpad bateria_autores.mjs). Pregunta UX para David: estáticas 96 por página, al filtrar el JS pagina de 24 en 24.
- [ ] Editoriales: aparcado hasta que libros y autores estén al 100 %.

## SEO, IA y monetización

- [ ] Hubs y enlazado (r13/r27), puerta de indexación por puntos, «libros parecidos», órdenes de sagas.
- [ ] GSC 08/11-05/12 (run 47874538142): 7 149 clics, 349 805 impresiones, CTR 2 %, posición 8,5.
  - Reset (Carlos Roca): 38 337 impresiones, CTR 0,67 %, posición 8,3. Meta actual «RESET: … (GROU), de Carlos Roca:
    tapa blanda, 256 páginas. Antes de elegirlo: para quién es y qué formato elegir.»: repite el título y la cola es
    genérica. Cambiar `_own_meta` (build-reading-catalogue.py) afecta a 24 000 fichas y a sus contratos de longitud y
    unicidad: ronda GPT y A/B en una muestra antes. Lo que más pesa es la posición, no el snippet.
  - [~] Rama `feat/titulo-sin-coletilla` (bd90b72e555, subida, sin PR): `display_title` en title, meta, H1 y migas.
    Medido en las 20 552 publicadas: cambian 5 393 titles, 0 de más de 75 caracteres, 0 sin autor, 0 repetidos.
    Abrir cuando haya hueco; anotar la fecha de despliegue para comparar en GSC el grupo con coletilla y el que no.
    08/12 03:00: REDUNDANTE. `seo/titulo-limpio-ficha` (dentro del lote #1942) ya hace H1, migas, title, meta y
    JSON-LD (alternateName con el original); 135f264d805 añade el ItemList del catálogo y de los géneros (rompía
    test_reading_itemlist_detail_title_parity). No abrir PR; borrar rama y worktree `titulo-limpio` tras fusionar
    #1942. GPT pedía grupo de control (1 000 fichas, ediciones de una obra en el mismo grupo, sin Reset): con el
    lote sale a todas; medir antes/después en GSC con la fecha de fusión de #1942 y las 5 393 fichas afectadas.
  - [~] P0 de GPT (08/12) para la ficha. Crítica GPT High 10/12 (scratchpad d9/p0ficha.md, chat 6b1adaf0): el
    title ya va sin precio; «Para quién es» ENTERO (no la primera frase) sube entre el botón de compra y «Formatos y
    precios», sin repetirse abajo (rama feat/ficha-para-quien-arriba, worktree ficha-lead; D2 se conserva). FAQ:
    NO (GPT afirma que Google retiró los resultados de FAQ el 07/05/2026; sin verificar). Medir antes/después en
    GSC con la fecha de fusión (9 907 fichas); GPT proponía A/B/C de 3 000 fichas, descartado por tráfico.
  - [ ] De la misma ronda, por orden: (1) distinguir formatos confirmados de enlaces de búsqueda en Amazon;
    (2) exportar GSC con el ámbito de búsqueda generativa (GPT dice `searchanalytics` acepta scope `generativeAi` desde
    09/12/2026: VERIFICAR en la doc antes de programar; GSC_SA_JSON ya existe); (3) detectar `que_formato_elegir`
    genérico (9 759 fichas, el más expuesto a repetir lugares comunes); (4) orden de lectura de sagas con enlaces
    (mirar antes qué cubre `series_block`); (5) sin texto de relleno para las 14 000 fichas sin módulos.
  - Mapa del sitio: 23 981 impresiones con CTR 0,23 %. «alice walker» 2 393 con 0,13 %.
  - Indexación de 46 URL: 37 indexadas, 7 «Google no reconoce esta URL» (sobre todo autores: mijail-bulgakov,
    elizabeth-strout, lewis-spence, martin-ortega), 2 «Descubierta: sin indexar». Todas en el sitemap, 200 e
    index,follow: es descubrimiento o presupuesto de rastreo. 2 527 de 3 106 autores tienen lastmod 07/12 (máxima
    fecha_actualizacion de sus libros). Comprobado 08/12: no es ruido; los 5 561 libros ya existentes con fecha
    07/12 cambiaron de categorías (reclasificación) y ninguno solo de precio. El lastmod es honesto: no se toca.
- [ ] **Monetización por toda la web (encargo 10/12): `.ci/monetizacion/README.md`.** Cosa a cosa. Primero el
  ratePlan de Amazon (HECHO 10/12: libros/Kindle 5 %, bonus Audible prueba 10 € y suscripción 15 €, Kindle+ 3 €;
  Audible en fichas fusionado en #2081). Luego las altas P0 de
  `.ci/monetizacion/altas.md` (17; las hace David): Fnac/Awin, AbeBooks, Rakuten (Kobo), TradeDoubler, eBay...
  Integrar cada una en un grupo pequeño de páginas con evento propio y medir antes de extender.
- [ ] Afiliados: plan en `.ci/estado-2026-12-04.md` (medir clics primero; solo tiendas que cubran lo que Amazon no).
- [ ] Portada por bloques (hoja v0.7/v0.8 en `.ci/portada-v07/`): SOLO INSPECCIÓN; informe A/B para David. #1892 no.
- [ ] README y docs públicas: decidir qué texto sobra (repo privado descartado: 2.000 min/mes de Actions).

## Diseño y monetización: veredicto GPT d3 (10/12 noche, chat 6b1b0b9e)

- [ ] Catálogo móvil: primera portada a <=450 px en 390x844 (hoy 636 con #2089). Orden: migas+H1 compactos,
  buscador «Título, autor o ISBN», solo «Filtros» y «Ordenar» (Mostrar dentro de filtros), pastillas de género al
  panel salvo las activas, los 4 enlaces secundarios y test/emociones/Telegram tras las 8-12 primeras tarjetas.
  Mantener H1, migas y enlaces en el HTML. Prueba Playwright con la posición de la primera portada (<=450).
  → SUPERADA por feat/catalogo-p0 (409 px a 390; 759 px el CTA en 1366). Antes, en rama feat/catalogo-movil-compacto (446 px a 390, 488 a 320; PR tras #2089). GPT (chat 6b1b0ec1)
  rectificó: pastillas se quedan en la fila junto a Filtros (coste 0 px). Quedan aparte:
  - [ ] Pastillas: activas primero y el resto por popularidad real.
  - [ ] A/B: enlaces secundarios tras la 8.ª tarjeta (~32 px más); medir ingresos/1.000 sesiones móviles.
- [x] Ediciones verificadas primero (ISBN/ASIN con precio); las búsquedas genéricas bajo «Buscar otros formatos». → HECHO: #2096 fusionada 11/12 (feat/formatos-verificados, sin tocar CSS). Casillas solo para formatos comprobados (precio, ficha o búsqueda por ISBN), con precio primero; las búsquedas genéricas pasan a un renglón «Buscar otros formatos en Amazon: …». GPT High 9/10; capturas fmt2-antes/después a 390 y 1280 px. P2: el clic del renglón no lleva el formato en la analítica.
- [x] Orden de lectura con compra en fichas de sagas (volúmenes anteriores y siguientes con portada y Amazon). → HECHO: #2093 fusionada 11/12 (70fd6dd1c58). Capturas antes/después + GPT High: aprobada (8,4/10), P2 aplicados en 28459369e70. 11/12: reflow al 200 % en rojo (botón de saga en nowrap, 49 casos; h2#genres-list.sr-only no reconocido, 9 casos) → arreglado en 369e97eb0e9 (la tarjeta se parte; la puerta reconoce sr-only por clase). En local, 0 px de desbordamiento a 320 px.
- [x] Lecturas afines como tarjetas comerciales → HECHO: #2095 fusionada 11/12 (rebasada sobre main tras #2093; CSS v81). Formato y botón «Amazon · precio» en cada tarjeta, 4 columnas, orden de la ficha: serie → más del autor → parecidos → sobre el autor → Telegram. GPT High: 8,5/10, P2 aplicados. Reflow rojo (títulos a 3 líneas sin clase) arreglado en 6968655d496.
- [x] P1 de GPT (11/12): en móvil, los botones flotantes tapaban tarjetas y botones de compra en las fichas. Resuelto en feat/afines-comerciales (91e62e4eeb9): por debajo de 700 px la ficha oculta el chat, la guía y Telegram. El botón de subir se queda encima de la barra de compra. La invitación de la guía ya no sale sola en las fichas desde #2093. Captura a 390: antes-flot-390 y v3-390.
- [ ] IDs de seguimiento por ubicación (catálogo, ficha, barra fija, afines, sagas): los crea David en Amazon
  Afiliados; métrica = ingresos por 1.000 sesiones, no CTR.

## Esperando a David

- [ ] CodeRabbit salta las PR `revision/paquete-*` desde ~19/11: el autor es un bot sin asiento. Asignar el asiento
  en el panel de CodeRabbit; si no, apagar el cron de `revision-existente.yml` (sin revisión no aporta nada).


## ÚLTIMO — Mejora de la web existente (07/12, solo con base 100 % estable y automática)

No rehacer la web: mejorar lo que hay, decidiendo junto con David. Se empieza cuando estén cerradas las PR, la CI,
la carga y el método.
- [ ] Nueva página de inicio que reparta bien al usuario (#1892 y portada v0.7/v0.8 como punto de partida).
- [ ] Menús y desplegables con mejor UX; llevar al usuario a donde busca.
- [x] Guía con pop-ups por zona (Driver.js, como automatizasinhumo): #1941.
- [ ] Mejor diseño sobre lo existente.
- [ ] Vídeos por zona en YouTube (y en la web si encaja) para atraer tráfico.

- [x] Autorreparación: candado para no abrir PR si ya hay una abierta para el mismo run/causa (duplicadas #2044, #2053, #2055, #2056 el 10/12).
  Hecho por #2059 (08:41 UTC, después de las duplicadas): `pr_que_ya_lo_arregla` compara el diff con las PR abiertas de cualquiera.
- [x] Comprobar la carga 48479744267 (success) y #2048 (fusionada).
- [~] #2085 (fix/origen-modo-gpt, auto-merge). Al fusionar, comprobar que:
  - Lao-Tse y San Agustín se regeneran y se publican con «a. C.»;
  - la primera tanda de fichas de autor sale `chatgpt-web-instant`;
  - qué proporción sale sin «parecidos».
  - Ojo: el bucle de textos (wt-textos-bucle) solo hace checkout de origin/main al arrancar (00:02); #2085 entra
    en las fichas desde el arranque del 11/12. Arreglo de clase propuesto: refrescar origin/main entre tandas
    (sin tocar el bucle en marcha; PR cuando haya hueco).
- [x] #2086 (fusionada 10/12; fix/diseno-catalogo-ficha): título en h1 dividido (obra + subtítulo), rejilla más
  aireada, etiqueta Novedad, descuento sin pastilla, CSS v72. Al fusionar, capturas de producción antes/después.
- [ ] Diseño PR 2 (ronda GPT 10/12): cabecera móvil de 56 px, subnav de 3, botones Filtros/Ordenar con panel,
  sin botones flotantes en el catálogo, 6 opciones por faceta + «Ver más», barra de compra fija en móvil en la
  ficha, «Consultar otros formatos», segundo CTA tras el texto editorial. Primeras portadas antes de 270 px en móvil.
  Hecho 11/12: «Consultar otros formatos» (#2096), flotantes ocultos en ficha <700 px (#2095), segundo CTA (#2098;
  GPT High lo APRUEBA y DESCARTA la barra fija en móvil por intrusiva). Quedan: cabecera de 56 px, subnav,
  Filtros/Ordenar con panel y portadas antes de 270 px. 6 opciones + «Ver todas» → PR #2099 (auto-merge; GPT APROBAR).
  P1 de GPT, hecho 11/12 en la rama feat/compacta-movil (PR tras #2100): la marcada ya no sube al primer puesto
  (02e51c4cc39, medido) y «Ver todas» lleva aria-controls (931b285d446). #2098 fusionada (e887da6aff6).
  En la misma rama: compactación a 600 px o menos y vistas al cajón; la primera portada queda en 300 px a 390x844.
  Faltan: radios nativos en «Estado de publicación», un tamaño de página único (96 estático, 24 hidratado) y la cabecera de 56 px.
- [ ] `fichas-editorial` sigue en High. Compararla con Instant (como en Flaubert y Colazo) cuando arranquen las editoriales, que van después de autores al 100 %.
- [ ] Arquitectura CI (veredicto GPT High 10/12):
  - P0.2: `preflight.py --changed|--full`, y que un contrato sin su HTML falle;
  - P0.3: reflow por impacto, con shards repartidos por duración.
- [x] 11/12: #2101 (revert del diseño 10-11/12) fusionada; superprompt en .ci/superprompt-2026-12-11.md: verde, fusionada y producción con el aspecto del 09/12. Diseño solo a petición de David.
- [x] 11/12 tarde: #2103 revierte hasta antes de #2011 (4 formatos en las tarjetas, portada sin «¿Qué buscas?», menú sin «Por emociones»). Fusionada; baselines visuales recapturadas (run 48753329812).
