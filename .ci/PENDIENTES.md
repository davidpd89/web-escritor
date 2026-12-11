# Pendientes vivos, versión limpia (11/12/2026)

Sacada de `.ci/PENDIENTES.md` y contrastada con origin/main, `gh` e informes del 11/12. `[ ]` pendiente · `[~]` en curso. Lo de arriba es copia literal; el estado real está debajo.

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

## Estado comprobado el 11/12 hacia las 13:30 (corrige lo copiado arriba, que se deja tal cual)

- Parity «Libros + Manecillas»: arreglado y en verde (#2105; run 48772716224).
- Telegram: #2107 fusionada; la ejecución de las 11:30 UTC salió bien (run 48773667660).
- PR abiertas: #2106 (Meta), #2108 (SEO), #2110 (autorreparación), #2111 (Instant), con auto-merge y CI sin acabar; #2112 (formatos) y #2109 (radar), sin auto-merge.
- `fix/checkpoint-borrados` ya está en main (#2090) y `chore/quitar-carga-en-curso` también (#1955): no hay que publicarlas.
- `fichas-editorial` ya está en Instant en `config/gpt-modos.json` (#2104). Perplexity, abandonado.
- Del superprompt del 11/12, siguen vigentes: no fusionar #1969, #2032 ni #2088; no tocar #2087 ni los bucles de textos y fichas.

## Decisiones de David sobre diseño (11/12 tarde; mandan sobre la sección C)

- [~] C1 (fecha «publicado hasta»): APROBADO. codex, .worktrees/ia-fecha.
- [ ] Ronda de filtros JUNTOS (C2+C3+C4): parte a parte (qué hay, sobra, falta, falla), referencias de las mejores webs,
  preguntas a David, se decide todo y se cambia de golpe en toda la web. Sin parches ni cambios sueltos antes.
- [ ] C5 paginación: la actual le parece demasiado (números, siguiente, «página 1 de 242», saltar, ir). Buscar la mejor
  referencia, enseñársela con capturas, con su OK copiarla.
- C6 y C7: David no sabía qué eran; explicados el 11/12, sin decidir.
- C8 y C9 (portada y menús): al final. C10 (test por emociones): sección nueva futura, prioridad baja.
- Monetización propia: prioridad baja, cosa a cosa cuando la web esté estable.
- Fichas sin sinopsis (18 278 de 23 137): explicadas el 11/12, esperando su decisión. No poner noindex sin ella.
  - [ ] Antes de decidir: medir en GSC cuántas visitas reciben y cuántas sinopsis se pueden conseguir de fuentes legítimas.

- 11/12 13:50, David: «vamos con 2, 3, 4 y 5». [~] portodiaz prepara el material en `C:\GIT\web-escritor\.ci\ronda-filtros\`.
- C6 (es DENTRO de la página de cada libro): para luego, con calma.
- [ ] C7 APROBADO («todo lo que lleve a Amazon es bueno»): título a Amazon en autor y género, formato junto al precio.
  La portada sigue llevando a la ficha y los 4 formatos se quedan. Tras #2112; enseñar captura antes de publicar.
- POSICIONAMIENTO DELEGADO entero (sinopsis, APIs, textos, repos públicos): decidir e implementar sin preguntar.
  [~] davidpd (arranca 14:41), .worktrees/ia-sinopsis. Sustituye la espera de decisión sobre fichas sin sinopsis.
- [x] C1: PR #2115 con auto-merge. [x] SEO invisible: #2108 fusionada.

- TOPE: davidpd89 no pasa del 60 % semanal (David la usa en el viaje desde el móvil para dar órdenes).
- [ ] Prioridad BAJA: que todo arranque solo tras reinicio o corte (sí, si no cuesta) y resumen semanal al móvil
  (no gastar tokens en cifras mientras falte la base estable).
- [ ] Filtros, cómo se trabaja: parte a parte, comparando con los mejores del mercado y copiando lo que funciona;
  no preguntar a David sus hábitos. Cuando acabe el material de portodiaz: ronda 2 con ChatGPT mirando la web y el
  repo (funcionamiento y contexto), en Medium si Instant no llega (el conductor solo admite instant/high: añadirlo).

- 11/12 15:00, samuel cerró fallos: [x] A11 (#2110 y #2114; tarea real con resultado 0 a las 14:52). [x] fotos: la rama
  no traía ninguna foto; main ya tiene 501 autores con foto. [x] Telegram stale-claim: un mensaje probablemente no salió,
  no se puede identificar; no se reenvía. B5: volver a medir Codex en autorreparación tras unos días funcionando, antes
  de quitarlo (el lanzador estaba roto). Rama remota fix/checkpoint-borrados ya en main, borrable.

- [~] FOTOS DE AUTOR (David: importante que todos tengan, gratis y automático): davidpd, .worktrees/ia-fotos.
- [ ] SEGUIMIENTO 18/12 (David lo pidió anotado): autorreparación tras arreglar el lanzador: cuántas pasadas, cuántas
  PR salen de Codex y cuánta cuota gasta; con eso, quitar Codex o dejarlo. Hacer junto a la medida de Actions (B8).

- [x] Filtros, material 1: `C:\GIT\web-escritor\.ci\ronda-filtros\guia.md` (inventario, fallos, 8 partes).
  [~] Material 2 (davidpd): Casa del Libro, Fnac, Waterstones y análisis de ChatGPT con web y repo -> `partes.md`.
  Fallos reales hallados (van en el rediseño, no como parche): botón Filtros del móvil sin respuesta ~4 s, contador
  23.137/21.258, Restablecer escondido, ventana de newsletter sobre la paginación.

- [x] A1 (#2113, QA de main en verde) y A3 (#2116). [ ] Comprobar publicación de textos de las 21:00 (aviso 21:37).
  [~] davidpd: ningún texto con marcado de ChatGPT ni nombres internos (.worktrees/ia-marcado), antes de las 21:00.

### Fallos de filtros a arreglar (David 11/12: que no se olviden)
- [ ] Móvil: el botón «Filtros» no responde unos 4 s al entrar.
- [ ] El catálogo dice 23.137 libros al entrar y 21.258 al tocar algo (publicados).
- [ ] «Restablecer» escondido al final del panel.
- [ ] La ventana del boletín salta encima de la paginación.
- [ ] Filtro de edad casi vacío (85 % sin dato).
- [ ] Repetidos: formato dos veces; «Tipo» y «Género» dicen casi lo mismo.
- [ ] Parte 1 (qué filtros se quedan) presentada el 11/12; falta respuesta de David.

### Consumo (11/12 15:27: davidpd 42 % de las 5 h, 16 % semanal)
- Causa: 4 trabajadores a la vez en davidpd más la autorreparación horaria (usa esta cuenta).
- Desde ahora: un solo trabajador en davidpd, esfuerzo medio, encargos acotados.
- [ ] David decide si la autorreparación se pausa durante el viaje (tarea web-escritor-autorepair).
- [ ] Fotos: al acabar el trabajador, ampliar a fotos promocionales de editorial y web oficial del autor.

## A) Se puede hacer ya sin David (por efecto en ingresos y estabilidad)

- [ ] A1. `main` en rojo desde #2103 en «Recommendations browser QA»: `catalogue-mobile-discovery` (1097 px frente a 1000) y `guia-web-browser` (pasos de inicio). Ajustar las pruebas, no el aspecto. Run 48758743909.
- [ ] A2. Formatos Kindle y Audible que faltan (13 de 60 libros de muestra): revisar-carga y fusionar #2112, lanzar la carga, medir y ver «Sigue adelante». `ia-formatos/.ci/ia-formatos-2026-12-11.md`.
- [ ] A3. Textos sin publicar desde el 10/12 (2598 fichas, 104 autores, 1159 veredictos): #2087 en conflicto y con 2 tildes en rojo (run 48649594496). Arreglar por clase sin tocar la PR; después, Lao-Tse y San Agustín con «a. C.» (aún no están en main).
- [ ] A4. Enlaces de Amazon: auditar web y datos (`scripts/audit-amazon-links.py`) y corregir por clase. Punto 3 de ia-formatos.
- [ ] A5. Propuesta de ingresos (Audible, Kindle Unlimited) con capturas; lo visible se enseña a David antes de publicar. Punto 4 de ia-formatos.
- [ ] A6. Informe que detecte formatos perdidos (`scripts/formatos_perdidos.py`, solo lectura, sin tocar workflows). Punto pendiente de ia-formatos.
- [ ] A7. Que contenido y bucles se recuperen solos: cerrar #2106 y desplegar la tarea de Meta (Edge 9265 sin escuchar a las 13:30).
- [ ] A8. Calidad de Instant: cerrar #2111 y medir autores sin parecidos (21 % frente a 4,5 %) y «no identificados». `ia-contenido-diagnostico-2026-12-11.md`.
- [ ] A9. SEO que no se ve: fusionar #2108, comprobar la meta nueva en producción y anotar la fecha. `ia-ci/.ci/seo-descubrimiento-2026-12-11.md`.
- [ ] A10. Cifras semanales: visitas (GSC), clics a Amazon y las 3 preguntas a las IA del 08/12 (entonces 0 de 3). Cola autónoma, punto 6.
- [ ] A11. Autorreparación: cerrar #2110 y comprobar que la tarea `web-escritor-autorepair` deja de salir con 1 (último resultado: 1, 12:20).
- [ ] A12. Redes sin revisar: Discord, respuestas con enlace de afiliado y publicaciones fijadas; mirar a mano el `uncertain:stale-claim` de Telegram (run 48767419509).
- [ ] A13. Avisos ntfy: solo lo que necesite la mano de David, una vez. Aprobado 11/12.
- [ ] A14. RAM: qué se queda abierto sin hacer nada. Aprobado 11/12.
- [ ] A15. Disco al 93 % (34 GB libres): decidir sobre los worktrees con commits sin subir, empezando por `cajon`, `diurna` y `editoriales`. `C:\GIT\web-escritor\.ci\limpieza-worktrees-2026-12-11.md`.
- [ ] A16. Fotos de autores: la carga no escribe datos desde el 08/12 según ia-contenido; comprobar si el paso sigue produciendo. Solo fuentes legítimas.
- [ ] A17. Bache en textos de libro: `encaje_documentado` cayó de 0,82 a 0,06 entre el 10 y el 11/12 (362 textos); causa sin determinar. Mismo informe que A8.
- [ ] A18. GPT: leer el consumo en Configuración → Uso y comparar una muestra por proceso Instant frente a High (autores ya medido).
- [ ] A19. SEO de fichas: meta propia más allá de #2108 (caso Reset: 38 337 impresiones, CTR 0,67 %) y `que_formato_elegir` genérico (9759 fichas). Ronda GPT antes; sin cambios visibles.
- [ ] A20. SEO sin cambio visible: hubs y enlazado interno, `work_id` por obra, sitemaps y JSON-LD; 7 de 46 URL (sobre todo autores) que Google no conoce. Cola autónoma, punto 4.
- [ ] A21. Comentarios de Codex sin triar en #1969 (5) y #2088 (2): arreglar lo real en PR aparte, sin fusionar esas.
- [ ] A22. La guía de la ficha dice «Lecturas de otros autores» (`assets/guia-web.js:70`), pero tras #2103 el bloque pone primero las del propio autor.
- [ ] A23. README y documentos públicos: decidir qué texto sobra (el repo sigue público).
- [ ] A24. Borrar `scripts/scan-radar-sources.py`: la lista vieja lo daba por quitado, sigue en main y nada lo referencia. En la próxima PR de limpieza.
- [ ] A25. Menor e improbable (#2005): una ficha aplazada que al releerse trae otro ISBN conserva el `isbn13` viejo (`reading_intake_pipeline.py`).

## B) Espera a una fecha o a otra tarea

- [ ] B1. 12/12 tras las 00:05: ver «turno N: revisión» en `bucle_fichas.log`, libros en Instant, y medir bloques y palabras.
- [ ] B2. Próxima ejecución real: comprobar el arreglo de sesión GPT en 9240 y el cierre de Edge en 9262 (RRSS 7274d075).
- [ ] B3. Tras A2: novedades a tiempo con portada y texto (encargo 11/12, punto 2; mismo código).
- [ ] B4. Tras A2: calidad de lo publicado, corrigiendo por clase (encargo 11/12, punto 4).
- [ ] B5. Tras A11: quitar Codex de la autorreparación (`night-autorepair.py:89`; 46 intentos, 0 PR), confirmando antes que no es culpa del script.
- [ ] B6. Con el bucle de textos parado: que `bucle.py` refresque origin/main entre tandas.
- [ ] B7. 14/12: cerrar las 7 noches de observación del HTML fuera de git (rutas, sitemap, RSS de Pinterest, Telegram, radar). Reescribir el historial, aparte y con decisión de David.
- [ ] B8. 18/12: repetir la medida de Actions (`.ci/auditoria-actions-2026-12-11/scripts`) y las métricas del método (`consumo_actions.py --dias 7`).
- [ ] B9. Hasta el 18/12 solo mirar: por qué las PR del radar no arrancan (#2109 sigue bloqueada).
- [ ] B10. Tras el 18/12: auditoría de producción solo de noche y fuera de la autorreparación.
- [ ] B11. Tras el 18/12, de uno en uno: coordinador único de Playwright (shards, sin navegador donde sobra, `ubuntu-slim`) y un solo workflow de QA.
- [ ] B12. Tras el 18/12: construir una vez por PR y compartir el artefacto; build incremental; consolidar las PR nocturnas de datos.
- [ ] B13. Tras el 18/12: corte de la QA de main a orquestador único (ADR 0004, P1b); `main-qa.yml` sigue en sombra y en verde.
- [ ] B14. Tras el 18/12: gate agregador con contratos por impacto (R4); `preflight.py` y reflow por impacto (P0.2 y P0.3); decidir si parity y pa11y deben bloquear.
- [ ] B15. Tras el 18/12: `sync_registries.py` (R2), regenerar antes del push (R7), agrupar pushes (R9) y automatizar lo que aún se repite a mano.
- [ ] B16. Tras el 18/12: instalar el gancho de la puerta previa (hoy sin instalar), sin que frene los push del bucle de textos.
- [ ] B17. Tras el 18/12: carga con errores tipificados, foto inmutable del raw, latido y reanudación, cargas pequeñas y un mes sin intervención.
- [ ] B18. Reabrir R8 (rojos heredados) solo si hay 3 o más rojos de main-contratos en 7 días.
- [ ] B19. Del 24/12 al 07/01: medir altas de la prueba de Audible en fichas (#2081, evento `audible-prueba-ficha`).
- [ ] B20. A 28 días de fusionar #2108: CTR de fichas sin sinopsis frente a las que la tienen. Medir también el título limpio (#1942, 5393 fichas).
- [ ] B21. Cuando `css-select` admita `css-what` 8: retirar la excepción temporal de la línea base (#2065).
- [ ] B22. Con autores al 100 %: fichas de editorial en la cola automática (comparar Instant) y retomar Editoriales.

## C) Diseño y UX: solo a petición de David, de uno en uno

Todo el rediseño del 09 al 11/12 está revertido (#2101 y #2103). Las ramas de diseño no se continúan.

- [ ] C1. Fallo de la fecha «publicado hasta» (11/12/2026 se leía 02): el arreglo (#2068) está revertido; sin volver a probar.
- [ ] C2. Filtros: quitar «Sin edad indicada», precio solo «desde/hasta» y aviso de precio sin formato (iban en #2068, revertido).
- [ ] C3. Filtros al estilo librería: facetas con recuento, cajón móvil, 6 opciones y «Ver todas», radios en «Estado de publicación» (revertido).
- [ ] C4. Catálogo móvil compacto: primera portada arriba, cabecera de 56 px, Filtros/Ordenar, pastillas por popularidad (`feat/compacta-movil`).
- [ ] C5. Paginación coherente (96 estáticas, 24 al filtrar) y atajo «Ir a resultados» con teclado.
- [ ] C6. Ficha: «Para quién es» arriba, formatos comprobados primero, orden de sagas con compra, afines como tarjetas y segundo botón (todo revertido).
- [ ] C7. Título que enlace a Amazon, ocultar formatos y formato junto al precio en autor y género.
- [ ] C8. Portada que reparta por tipo de visitante (prototipo del 08/12 y `.ci/portada-v07/`, solo inspección; #1892 no se fusiona).
- [ ] C9. Menús y desplegables con mejor UX, y diseño visual coherente (colores, portadas alineadas).
- [ ] C10. Emociones y test de lectura en página propia: sin páginas desde #2103; quedan `config/reading-moods.json` y el script de veredictos.

## D) Solo puede hacerlo David

- [ ] D1. Llevar el arreglo de X al portátil: `ENVIAR_ARREGLOS_AL_PORTATIL.bat` aquí y `6_TRAER_ARREGLOS.bat` allí.
- [ ] D2. Credenciales de ChatGPT para el login automático (hoy no hay) o entrar a mano cuando avise.
- [ ] D3. Decidir sobre enlaces nuevos hacia autores con una sola ficha (visible). Informe de SEO del 11/12.
- [ ] D4. Decidir noindex o niveles para las fichas pobres (18 278 sin sinopsis). Mismo informe.
- [ ] D5. Cloudflare: portadas servidas desde `davidpd89.github.io` y páginas sin ETag. No se toca sin su permiso.
- [ ] D6. CodeRabbit: asignar asiento al bot; si no, apagar el cron de `revision-existente.yml` (tras el 18/12).
- [ ] D7. APLAZADO (no insistir): IDs de Amazon por ubicación y altas en otras tiendas (`.ci/monetizacion/altas.md`).
- [ ] D8. Monetización propia cuando él quiera: precio de talleres y visitas en `eventos.html`, productos y publicidad. `.ci/monetizacion/README.md`.
- [ ] D9. Vídeos de YouTube por zona.
- [ ] D10. El checkout principal `C:\GIT\web-escritor` va 393 commits por detrás de origin/main: decir cuándo se actualiza.

## Quitado de la lista vieja y por qué

- **Hecho y fusionado (se conserva tras las reversiones):** menús (#2043), guías (#2071), novedades 7 días (#2047), autores (#2048, #2085), atlas y concursos (#2040, #2043), Discord por género (#2092), recompra de Kindle y audio (#2066), modo GPT por proceso (#2080, #2104), puerta previa y método (#1924-#1935), corte del HTML (#1934), `llms.txt` por género (índice de 7,5 KB en producción), consulta GSC de IA (#2083).
- **Hecho aunque seguía abierto:** punto de guardado con borrados (#2090), aviso de main en rojo (#2090), retirada de `carga_en_curso` (#1955), cupo de Perplexity (ya en `meta_web.py`), parity (#2105), Telegram (#2107), texto de guía del 09/12 (aplicado; ver A22).
- **Revertido por #2101 o #2103:** el rediseño (portada con «¿Qué buscas?», emociones, catálogo compacto y filtros, bloques nuevos de la ficha); lo que sigue teniendo sentido está en C.
- **Descartado:** Perplexity; rama `data/fotos-autores-2026-12-09` (frente a main solo añade la marca `foto_wikipedia_probada` en 248 autores, que ningún script lee: #2064); `fix/isbn-prefijo` (ya en main, #1954); FAQ en fichas; Merge Queue; paleta o tipografía nuevas.
- **Decisión ya tomada:** robots/Cloudflare e `ai-input` no se tocan (11/12).
- **Duplicado o caducado:** «Resumen del traspaso», encargos nocturnos del 07 al 10/12, registros de avance, medir CI con 20 PR (lo sustituye B8), inventario histórico de procesos GPT y #1928 (cerrada).

## Anotado 11/12 tarde (resúmenes, PR #2118 fusionada)
- [ ] La carga nocturna hizo 0 peticiones de sinopsis (run 48693367783): presupuesto agotado y un error distinto de 404 para todo el lote. Encargar.
- [ ] Comprobar que la próxima carga publica resúmenes propios; medir ediciones duplicadas y canonical.
- [ ] David, sin prisa: uso de sinopsis de terceros (detalle en .ci/ia-sinopsis-2026-12-11.md); permisos CEGAL/DILVE, Penguin, Planeta.

## Anotado 11/12 tarde (fotos, PR #2120)
- [ ] Tras la carga nocturna contar autores con foto (11/12: 501 de 3.378).
- [ ] Falta lo pedido por David: investigar con GPT Instant más fuentes gratis y legales de fotos. El trabajador no lo hizo; encargar.

## Comprobación 11/12 ~21:40 (textos de las 21:00)
- [x] Corrección de marcado #2119 fusionada a las 15:17Z, antes de publicar.
- [ ] Publicación: #2087 cerrada y sustituida por #2128 (4.388 fichas, 370 de autor; creada 20:14Z). Con checks en marcha, sin auto-fusión y sin fallos a la vista. Revisar mañana que se fusionó y que no hay restos de ChatGPT en producción.
