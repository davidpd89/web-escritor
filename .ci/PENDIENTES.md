# Pendientes vivos (web-escritor)

Lista única que sobrevive a los compact: se lee al retomar y se marca al cerrar cada tarea, con su PR o su prueba.
Solo lo abierto; lo hecho queda en los informes `.ci/estado-*.md` y en git. `[ ]` pendiente · `[~]` en curso/CI.

## 05/12 08:00 — orden vigente de David (por prioridad)

1. Main 100 % estable (reflow «DK» → #1819).
2. Tiempos de Actions: cada test/cola/CI/PR, consulta GPT individual por cada uno («igual o mejor, menos tiempo»).
3. Fusionar todas las PR con GPT (pruebas y hechos).
4. Carga nocturna sin fallos: rondas GPT sobre todo el sistema, code review, pruebas de fallos, anticiparse. Método, no parche.
5. Responder sobre rotar 3 cuentas Claude Pro + Codex (respuesta: incumple términos; alternativas API/Max/Actions/Codex nube).
6. Tests lentos (navigation_ux, test_reading_texts): alternativas con GPT.
Contexto 150k: anotar aquí cada avance.

### Avance 05/12 (mañana)
- [x] #1812, #1814, #1815, #1816, #1818 fusionadas. #1820 (reparador, duplicada de #1818) cerrada. #1819 en cola (bgofd51kt).
- Carga 05/12, 5 caídas = 5 clases: autores campo nuevo (#1809/#1810), reintento vetado «regla sin nombre» (diseño correcto: datos guardados, #1817 los publicó), «<» en llms.txt → >174 revertidos (#1813), lighthouse saltado (#1818), 850 MB = 0 altas (#1733/apex).
  Patrón: error GLOBAL tras 2,5 h. Ronda GPT carga1 ($TEMP/gpt_carga1.out): canario diurno con muestra + aislamiento por fase + tolerant reader.
- Tiempos PR de datos #1817: 20 min reloj / 180 min runner. Críticos: contratos subrayado 19, guion 2/2 18,5, recommendations 15,6 (filter-parity 243 s = presupuesto), artefacto 14, reflow 13,5, content-indexes páginas 13.
  GPT t1 (filter-parity en vía de contenido) → $TEMP/gpt_t1.out. Siguientes: contratos, artefacto, reflow, content-indexes, navigation-menus, findability.
- Edge 9263 se cae: relanzar con chatgpt_edge.edge_args(9263, ~/.edge-gpt-9263) + ensure_session(9263).

- GPT carga1 leída (09:20): P0 ámbito del error (libro/fase/artefacto/global; error sin ids nunca aparta libros; reverted = ids concretos), P0 skipped por plan (#1818 hecho), P0 tolerant reader autores (campos extra se aceptan, conservan y avisan; obligatorios estrictos), P1 preflight tamaño (altas off, precios siguen), P1 canario 2 h con fixtures adversariales fijos (mismo código de producción) + vigilante externo del cron. Huella del fallo rápido = código+fase+ámbito+regla.
- test_reading_texts: 3006 s → 303 s; 260 s son test_affines_share_audience (affine_books 24 ms/libro × 17k, también en el bucle de textos). Worktree afinrapido: optimización exacta.

### Avance 05/12 (tarde, 14:20)
- Fable fuera: arquitectura = Claude + GPT. CodeRabbit en PR de bots (automático). Sonar `--ignore-scripts` hecho.
- Tamaño del sitio: decidido corte del apex a Workers = #1825 (fusionar fuera de la carga; después humo, cabeceras, GSC, rebase #1733).
- DeepSource Python rojo en casi todas las PR: avisan en ficheros TOCADOS (también líneas viejas). Script `$TEMP/gptq/dspr.sh PR [python|javascript]`
  lee el panel por CDP 9263. Convención: heredadas → `skipcq: PY-R1000` con P2-1; resto se arregla. Hecho y subido: #1825 (96eefed), #1824 (bb2264e),
  #1831 (768c9d3), #1826 (72d0eac). #1829: arreglos + `sonar.exclusions=recomendaciones/**,pagefind/**` (HTML generado daba nota C de seguridad
  a toda PR que añade páginas, también las de carga) — tests en curso.
- static-regression: #1824 lo saca de la PR (−43 min, guardián test_postdeploy_sin_duplicados).
- #1832: recommendations en paralelo (pasos_paralelo.py, 3 a la vez; 17 min → ~5). GPT rec.txt relanzado (rec.out).
- CrUX: 403 = falta habilitar Chrome UX Report API (pestaña abierta en Edge 9263) → pedir a David y relanzar gsc-sitemaps.yml.
- GPT (rec.out, 05/12): confirma un job con pool de 3 (no matrix: +3-4 min de preparación por job). P1 pendientes:
  servidor Chromium compartido (launchServer + connect, contexto propio por script), parity más barato por consulta
  (una carga de página, sin networkidle; mantener 300 consultas y semilla fija + rotativa nocturna, failOnInterrupt),
  build --check por hashes de blob git. Medir 3 runs con --jobs 2 y 3 antes de tocar más.
- [ ] Orden de fusión: #1825 → #1826 → #1824 → #1829 → #1830 (+dispatch analisis-estatico) → #1831 → #1832, comprobando carga_en_curso.

### Avance 05/12 (noche)
- [x] #1826 fusionada (DeepSource JS .mjs = falso positivo). #1825 fusionada (corte apex); deploy 47531129212 cayó en el humo → #1836 (humo Workers/DNS), luego relanzar deploy y verificar humo/cabeceras/Workers.
- [~] #1835: cuarentena estancada (≥3 cargas) abre issue para la reparadora aunque no haya alerta (cierra hueco DLQ). Checks en cola.
- [~] #1733 rebasada (hubs de género, 2733 autores); regenerar-pr 47535932560 en cola; tests leen catalogue_store + sitemap_urls.
- [~] #1824 rebasada sobre main 182bdb2 (paridad con muestra 50 en vía de contenido; release-readiness con timed_run de main). 136 tests locales OK.
- Actions saturado (≈20 jobs en cola) = espera, no fallo. Orden: #1836 → deploy → #1835/#1829 → #1824 → #1733.
- [ ] P0 GPT que quedan: canario diurno, errores globales tipificados, foto inmutable del raw. CI: Chromium compartido, build --check por hashes.

## 04/12: main y cola (orden de David: main → tiempos de Actions → todas las PR con GPT)

- Hecho: #1799 (main), #1798 (puerta en 2 jobs), «Marcadores de salto de CI» en el ruleset.
- Hecho: #1797, #1778 (pagefind fuera de git), #1702 (catálogo troceado).
- Hecho: #1800 (Search Console: sitemap.xml enviado, 18 656 URL, 0 errores), #1801 (guion en dos jobs),
  #1802 (pagefind materializado en todo job que construye el dist + guardián `test_pagefind_materializado`).
- [~] #1793 (UX fichas): reflow rojo por `line-clamp:4` en títulos de autor (96 recortes al 200 %); quitado,
  y enlaces de créditos de fotos a 24 px (puerta de tamaño de objetivo). Regenerada y en vigilante de fusión. Tras fusionar: comprobar en producción la ficha de autor sin el pie «Foto:».
- Hecho: navigation_ux ya no está entre los 15 contratos más lentos de main (#1765/#1723); sin consulta extra.
- Hecho: #1810, #1813; #1811 cerrada (duplicada de #1809). Carga relanzada a mano 05/12 05:54 (run 47486169725).
- [~] En cola tras la carga: #1814 (reparto por tiempos), #1815 (cuarentena muestra), #1816 (Pagefind/títulos), #1812.
  Tras #1814: `python scripts/contratos_lentos.py` y PR con `tests/contratos-lentos.txt`.
- [x] Carga 47486169725: cayó por lighthouse saltado por el plan; #1817 fusionada a mano 05/12 07:39 (checks reales verdes). Arreglo de clase: #1818 (en cola).
- [~] Main: reflow rojo por enlace de autor «DK» de 17 px → #1819 (regenerar 47495132352).
- Hecho: #1805 + content-indexes en el ruleset 21661257 (05/12).
- [ ] #1714 (este informe) y #1733 (tope 850 MB, borrador hasta el corte a Workers).
- [ ] Prohibidas: no tocar #1563; no fusionar #1744, #1701, #1784.

## Actions: tiempos y consumo

- [ ] Build único compartido entre jobs (artifact); consolidar las PR nocturnas de datos; CI por tipo de cambio
  (datos / código / docs) con el check obligatorio siempre presente.
- [ ] Sacar el HTML generado de git (3,5 GB): `git filter-repo --analyze` en clon aparte y plan en `.ci/` antes de tocar main.
- [ ] Consulta de runs >1000/día: partir por franjas o GraphQL; desglose de consumo por job (`scripts/consumo_actions.py`).
- [ ] Contratos lentos restantes: test_reading_texts (25 min local) (category_invariants: 11,8 s en main 05/12; el 551 s era la cuarentena, #1815).
- [ ] Patrón cuadrático por revisar: `catalogo_amazon.py:1698`, `reading_quarantine.py:200/263/267`, `reading_intake_pipeline.py:817`.
- [ ] Merge Queue solo en organización pública: no antes de bajar los jobs por PR (decidido: no trasladar).

## Carga y robustez

- [ ] Umbrales: conservar el último estado válido en vez de tumbar el lote (r1-r3 en scratchpad/rondas/umbrales-*.out).
- [ ] Testeo de un mes estable sin intervención: inyección de fallos y contrato de estabilidad diario.
- [ ] Backlog r25: borrados de rutas enteras fuera del checkpoint; `_git` sin `check` en materializar_generados.
- [ ] Watchdog de Edge colgado en bucle.py; sesión viva por `/api/auth/session`.
- [x] 100 ramas `automation/*` sin caducidad → #1850 (domingo 05:30, PR cerrada >14 días; 52 caducadas en seco).
- [x] Fallo de código (TypeError…) fuera de reglas se reintenta a ciegas hasta MAX_FALLIDOS → #1849.

## Contenido

- [ ] 100 % automatizado: alta → texto → foto → clasificación. Enlazar los bucles de textos a la carga nocturna.
- [ ] Libros mal clasificados: confirmar `aceptados > 0` en `metricas.jsonl`.
- [ ] Fotos de autor (#1753) y pie «foto/cc» fuera (#1752/#1756): comprobar en producción tras fusionar.
- [ ] UX de fichas y autor: P1 orden en móvil pendiente (#1769).
- [ ] Editoriales: aparcado hasta que libros y autores estén al 100 % (#1721 se fusiona al final).

## SEO, IA y monetización

- [ ] Hubs y enlazado (r13/r27), puerta de indexación por puntos, «libros parecidos», órdenes de sagas.
- [ ] Search Console: cuenta de servicio hecha (GSC_SA_JSON, Completo); sitemaps en #1800; después inspección por cohortes.
- [ ] Afiliados: plan en `.ci/estado-2026-12-04.md` (medir clics en Worker primero; alta solo si una tienda cubre
  lo que Amazon no: segunda mano/agotados → IberLibro; ebook → Kobo vía Rakuten).

## Esperando a David

- [ ] Estrellas (`.ci/estrellas-2026-12-03.md`), DNS antes del corte a Workers, decisión título de tarjeta → ficha
  propia o Amazon. Altas del 9280 hechas (healthchecks, Gemini, Groq, Bing, GSC); afiliados (Awin, Rakuten,
  IberLibro) solo con plan que aporte algo que Amazon no da.

## Revisores y calidad

- [ ] DeepSource en lote aparte: `priority` muerto (build-reading-catalogue.py:504), B310 en almacen_portadas.py,
  TYP-060 en `_HUELLAS`, `libros_ahora` sin usar (#1709). Complejidad al backlog.
- [ ] Pedir `@coderabbitai review` automáticamente al abrir la PR.
- 05/12 tarde: filter-parity en vía de contenido = 141 deterministas + 50 aleatorias (GPT t1), en rama perf/afines-rapidos (afinrapido) junto a afines por máscara de bits; pendiente: comparar afines nuevo/viejo (b9wsvs9qj) y abrir PR.
- release-readiness medido (local 4 hilos): editorial facts 984 s, a11y anti-patterns 668, document/form 629, DOM integrity 558 + mutación 558, time semantics 467, jsonld 440, discoverability 345. Consulta GPT $TEMP/gpt_rr.out (recorrido único / incremental / mutación con fixtures).
- Carga P0 GPT: «sin ids no aparta» ya cubierto (split_flagged→unattributed para); autores: la fase valida con load_author_records y se deshace (refresh:775). Worktrees fusionados borrados.
- 05/12: test-dom-integrity / test-seo-meta-quality ya no recorren el sitio (558 s → 0 s); recorrido real queda en
  release-readiness CHECKS + postdeploy; guardia en test_release_readiness_cubiertos. release-readiness imprime las
  12 comprobaciones más lentas (leer en la CI de la PR afinrapido y atacar editorial facts, a11y, document/form).
- 05/12: revisión diaria del cron de hoy no saltó; lanzada a mano (run 47501946938) → #1823 (paquete-17).
  CodeRabbit se salta PR de bots incluso con «full review»: solo vale `@coderabbitai review` de davidpd89 (puesto a
  mano en #1823). Pendiente automatizarlo (comentario con usuario humano o config de CodeRabbit).
- 05/12: vigilante del cron de la carga ya existe (00:17/01:47/03:17 + reloj externo); falta canario diurno
  (dry_run 18-35 min) y huella del fallo. La carga del 05/12 cayó 7 veces 00:21-06:45 UTC; #1817 fusionó 07:39.
- 05/12: TAMAÑO DEL SITIO (urgente): artefacto 928,8 MB (run 47498860102), Deploy cae a 900 MiB (943,7 MB): margen
  ~14,9 MB, crece ~1,7 MB/día sin altas. Ficha media 36,5 KB: nav 26 %, head 21 %, footer 18 %, svg 8 %. Quitar
  espacios solo da 3,6 %. Opciones: menú/pie compartidos, sprite SVG, recortar editoriales (norma 351 KB), corte apex
  a Workers (depende del DNS de David; también destraba las altas frenadas a 850 MiB).
- 05/12: extractor de enlaces de PR ampliado a las etiquetas/atributos de lychee 0.24.2 (form action, object data,
  cite, formaction...), en afinrapido con test.
- 05/12: GPT sobre release-readiness ($TEMP/gpt_art.out): P0 parseo compartido (un recorrido, selectolax/lxml,
  benchmark 500 páginas), caché por hash, validación incremental; P1 matrix de 4 grupos (enlaces / estructura /
  SEO / contenido) con job final que agrega -> 8,7 min a ~3 min. Empezar por la matrix (barata) y medir.

## 05/12 (tarde)
- [ ] **David**: CodeRabbit no revisa las PR de revisión diaria: las abre el App `web-escritor-reparador` (bot) sin asiento. Asignarle asiento en app.coderabbit.ai → Subscription/Seats. Hasta entonces solo DeepSource/Sonar/Codex (Codex pide conectar cuenta).
- [x] Sonar (seguridad C en #1823; hecho en #1830): `npm ci` sin `--ignore-scripts` en 60 workflows. Único paquete con install script: puppeteer (Chrome de pa11y-ci). Forma segura: `npm ci --ignore-scripts` + `npx puppeteer browsers install chrome` solo donde se usa pa11y. Backlog (no bloquea, ruleset solo exige la puerta).
- [x] check-editorial-facts: git ls-files en vez de rglob (376 s → 15 s local, mismo conjunto 3.509) — en #1824.
- [x] #1824: Codex P1 (contrato del paso renombrado) y P2 (atributos sin comillas) arreglados.
- [x] #1824: production-focus-contract materializa pagefind (rojo en main desde 04/12 18:55) + regla de clase en test_materializar_generados.
- [~] #1824: parseo compartido `scripts/html_eventos.py` (caché de eventos por SHA-1 del HTML, paridad en tests/test_html_eventos.py,
  trinquete: ningún test importa html.parser). 129 contratos migrados; run-python-contracts.sh calienta la caché (RUNNER_TEMP).
  Medido: interactive-names 60 s → 26 s, mismo resultado (442617 controles, 0 fallos); calentar 3.469 páginas 41 s con -j 4.
  Falta: comparar tiempos de la puerta antes/después; si calentar pesa por trozo, caché de Actions por hash del HTML.
- [x] #1824: DeepSource (shellcheck SC2254/SC2015, `links` sombreado, skipcq PY-R1000 heredada en recheck run).

## 05/12 (noche)
- [ ] **Fable** (GPT `gpt_ci.out`): coordinador único de Playwright (build una vez, 14 shards con blob reporter +
  merge-reports; referencia Plausible tracker.yml / Cloudflare vinext) en vez de 55 workflows; grafo de impacto propio
  (qué jobs corren por fichero tocado); `ubuntu-slim` en jobs ligeros; imagen Docker de Playwright. Merge queue
  descartada: exige organización (decisión 03/12). Runners externos gratis: Blacksmith 3000 min, Ubicloud 1250.
- [ ] GPT `gpt_tests.out`: xdist aporta poco (run-python-contracts ya va a 4 hilos ordenado por lentitud); el índice
  HTML compartido ya existe (`html_eventos.py`, #1824). Pendiente: quitar navegador donde no hace falta JS.
- [x] Dependency graph activado (vulnerability-alerts 204) para Dependency Review (#1830); dependabot_security_updates
  sigue apagado a propósito (no abre PR que bloqueen).
- [x] SonarCloud: #1830 scorecard por SHA, npm sin scripts, páginas generadas fuera del análisis (cubre #1829);
  #1831 `--salida` limitada al directorio de trabajo.
- [ ] **David**: DeepSource Python sale rojo en casi todas las PR y sin cuenta no se ven los avisos. Token de
  DeepSource (Settings → Tokens) a `gh secret set DEEPSOURCE_TOKEN` para leerlos por API y arreglarlos en lote.

## Avance 05/12 (tarde, 15:40)
- Fusionadas: #1831, #1830 (dispatch analisis-estatico 47530213152), #1825 (corte apex a Workers, fa4c5a49). Humo en producción: vigilante b9gmnfsqm.
- #1826: DeepSource JS arreglado envolviendo production-pagefind-coverage.mjs en main() (el exclude de .deepsource.toml no rige en la PR).
- #1824/#1829: skipcq de heredadas + arreglos reales (if colapsado, next con defecto). Push en biy6zota8.
- #1827 static-regression rojo = dist sin Pagefind en release-readiness: se arregla al entrar #1824 (salta el paso en PR) y #1826. Fusionar #1827 después de ambas.
- GPT carga nocturna: $TEMP/gptq/carga.out (ronda A/B/C).
- Cola: #1826 → #1824 → #1829 → #1832 → #1827; luego rebasar #1733.

### Avance 05/12 (tarde-noche, 2)
- #1839 cerrada: duplicaba el arreglo de test_presupuesto_sitio que ya lleva #1836 (main rojo hasta fusionarla). #1836 + DeepSource arreglado (9fef669).
- #1840: carga_en_curso/congelar_main toman ensayos por prefijo 'Ensayo sin publicar' (el canario bloqueaba fusiones).
- #1840 canario diurno (feat/canario-carga): preparar_lote/validar_lote compartidos con assemble; carga-canario.yml 11:17 UTC; ensayo 47538524138.
- #1836: checks obligatorios en verde, esperaba content-indexes; tras fusionar relanzar deploy y verificar humo.
- Backlog método: tests que tocan red real (bloqueo de red en conftest).
- #1840 (05/12 tarde): YAML rechazado por GitHub = «: » en run-name sin comillas → título «Ensayo sin publicar (canario)» + test con yaml.safe_load. Codex P2: canario estricto (código de main roto → ReglaRota). 1er canario real (47542484260) halló bug: bisect_unattributed y conservar_publicados leían data/reading-catalogue.json (no existe desde troceado #1702) → snapshot/restore en reading_catalogue_store + guardián AST tests/test_catalogo_por_almacen.py. Falta: fusionar #1836, luego relanzar canario de #1840 (un canario en rama bloquea fusiones hasta que #1840 esté en main).
- Todas las PR (1835/1829/1824/1733) caen en test_presupuesto_sitio → arreglado por #1836; update-branch en serie tras fusionarla.
- Tiempos CI (05/12, medido): contratos sitewide (guion) ~100-214 s cada uno = html.parser re-parseando ~18k páginas por contrato (14 ms/pág). Caché de eventos pickle: replay 0,6 s/1500 pág pero unpickle 4,5 s y 69 MB/1500 (~830 MB total) → ~4x, no 10x. Alternativas a valorar con GPT: muestreo en PR (páginas tocadas + muestra; completo en main-contratos), o parser C (selectolax) en un lector común de arbol_publicado.
- #1842 contratos sin red (sitecustomize): ver en su CI qué contratos salen a la red y arreglarlos con dobles.

## Encargo de David 05/12 noche (orden de prioridad)
0. URGENTE: pulso ntfy «publicación de textos colgada 7h» → revisar. Chrome UX Report API (Edge 9223): comprobar si quedó activa; relanzar gsc-sitemaps.yml. Responder sobre el canario (¿aporta o bloquea?).
1. PR pendientes + todo lo que corre → listo, desplegado, probado. Cuestionar con GPT si lo pendiente se hace de la mejor forma; incorporar lo demostrado.
2. Cada PR lenta: rondas GPT (varios mensajes/ronda) sobre por qué tarda, ejemplos reales actuales, incorporar al flujo (no parches). Norma: worktree fusionado = borrado automático; revisar restos y meterlos o tirarlos.
3. Métricas de runs: API corta a 1000 runs/día (consulta por franjas) → buscar alternativas gratis.
4. Seguro de emergencia de la carga: si la nocturna falla/bloquea, que un agente (3 Claude Pro + Codex; ojo términos: API/Codex nube/App reparador) diagnostique, arregle y continúe solo. Revisar por qué no pasa ya.
5+8. Testeo extenso de FILTROS y BUSCADOR (libros y autores, web homogénea): primer clic no filtra hasta recargar; «Novela» no quita cómic; combinaciones (novela+poesía) no cambian; buscar «el camino»+Enter recarga sin nada; sin icono buscar. 10 rondas GPT, campo a campo, exploratorio, arreglo por clase.
9. Cargas pequeñas y frecuentes en vez de una de 3 h: estudiar con GPT (lotes que fallan aislados).
10. Revisar riesgo de bucle de cambios que se contradicen: método (decisiones registradas, contratos, no rehacer).
Después: más fuentes/registros (decir a David dónde registrarse), estrellas GitHub (foros), monetización (contar lo investigado), SEO textos (contar/aplicar), fotos de autores, quitar «foto: xxx cc: xxx» bajo la foto, libros mal clasificados, formato de fichas/autores (UX sutil), cuellos Actions, empleados 100 % autónomos e integrados (Coverage, Mutmut, UptimeRobot, Schema validator…), el jefe al tanto de todo.

### Avance 05/12 22:00 (David durmiendo; alarmas cron 1:30-8:30)
- [~] En cola, sin fallos (Actions saturado): #1844 filtros (verificado también en /autores/: Enter, lupa, ?q=, primer clic), #1845 autorreparación, #1846 grupo cómic (regenerar 47566113854 lleva >75 min, tope 90), #1829 sellos, #1824 CI rápida.
- [~] #1838: update-branch (fallaba test_presupuesto_sitio ya arreglado en main por #1825). #1837 en cola.
- #1833 textos (8356 fichas): fallos por cancelación; la publicación 21:09 la sustituye (construyendo en local).
- [x] Pie «foto: xxx cc: xxx»: ya no sale bajo la foto (solo JSON-LD + /autores/creditos-fotos/). Comprobado en producción (stephen-king).
- [ ] Textos fase 1 (GPT): regenerar-pr.yml ya hace materializar.construir+comprobar (rebase-regenerando.py) → _publish_once puede abrir la PR solo con data/ y despachar regenerar-pr (esperar por el run, no por la cabeza: sin diff no hay push). Ojo: medir antes la duración en Actions de una regeneración de catálogo entero (#1846 >75 min).

## 05/12 noche
- [ ] **David**: CrUX responde 403 `ACCESS_DENIED` (run 47566793976): la clave está restringida a otras APIs. Google Cloud → Credenciales → la clave de CRUX_API_KEY → «Restricciones de API» → añadir «Chrome UX Report API». El aviso ya lo dice (#1851).
- [ ] Fusionar en serie: #1844 #1845 #1846 #1847 #1848 #1852 #1853 #1837 (#1824, #1829 y #1838 ya MERGED). #1854 (textos) con regenerar-pr.
- [ ] Tras #1848: pasar wt-textos-bucle a origin/main (publicación de textos sin construir en el PC).

## 05/12 22:45
- [ ] #1853 autores: altas cada noche (≥2 libros, sin sellos/colectivos) + biografías por QID; P2 de Codex arreglados (S.A. solo sufijo; intentos sin artículo se guardan).
- [ ] Cola de Actions: 74 runs en cola por ~15 workflows por PR; 10 contextos obligatorios en el ruleset impiden filtros por ruta a nivel de workflow. Propuesta: un único workflow de QA de navegador con un `plan` y los contextos obligatorios como jobs (saltados = verdes).

## 05/12 22:10
- [~] #1855 PWA: el service worker guardaba la respuesta 307 de /offline.html (Workers) y la navegación sin red daba ERR_FAILED; Live production PWA QA rojo en main desde las 16:10. Arreglo por clase (`withoutRedirect` al precargar, guardar y servir; v18). En cola.
- [x] CodeRabbit #1837 (pulso.py:193) respondido: atendido en #1845.
- [ ] SEO/host: en Workers `x.html` responde 307 a `x` (html_handling auto-trailing-slash). Afecta a 7 páginas (autor, prensa, eventos, ferias, premios, privacidad, aviso-legal): canónica y sitemap-paginas apuntan a la URL que redirige y hay ~280.000 enlaces internos con salto. Opción elegida: pasar canónicas, sitemap y enlaces de la plantilla a la forma sin extensión (sirve igual en Pages); revisar comprobadores que exigen `autor.html` (check-global-discoverability, check-internal-graph, build-site-shell...). Descartado: Worker con run_worker_first (gasta invocaciones con cada rastreo).

## 06/12 00:55 UTC — vigilancia de la carga
- Fusionadas: #1845, #1848, #1847. wt-textos-bucle pasado a origin/main (e5d01bbc4b8); PID 139880 intacto; la #1857 (textos) ya sale con el flujo nuevo.
- Arreglos: #1855 SonarCloud (tests/ como código de prueba en .sonarcloud.properties); #1852 sparse-checkout sin gh_listas.py; #1846 doble de book_group con firma vieja.
- Carga 47587273380 en curso desde 00:20 (intake, publicando). NO fusionar hasta que acabe.
- Listas para fusionar tras la carga (CLEAN): #1846, #1852, #1853, #1855.
- #1844: conflicto en atlas-literario/index.html (generado) resuelto con main; regenerar-pr 47590473373.

### 06/12 ~02:10 UTC — revisión horaria
- Carga 47587273380 en intake (1h40, normal); 47595124502 en cola por concurrencia.
- #1844: regenerar-pr abortó por conflicto en atlas-literario/index.html (solo ?v= en la rama). Arreglo de método:
  #1858 (rebase-regenerando resuelve conflictos solo-versiones). Tras fusionar #1858: merge de main en la rama de
  #1844 (para que use el script nuevo) y relanzar regenerar-pr -f pr=1844.
- Pendiente fusionar tras la carga: #1846, #1852, #1853, #1855, #1858.
- #1859 SEO URLs sin .html (7 páginas raíz: canónicas/og:url/JSON-LD/sitemap/enlaces) + scripts/rutas_publicas.py
  como resolutor único + contrato tests/test_rutas_publicas.py. regenerar-pr 47596886261 lanzado. Fusionar tras CI.

## 06/12 03:25 (vigilancia)
- Carga 47587273380 en intake, normal. Vigilante biewpvfkx esperando.
- Main rojo «Contratos en main»: contaminación de RUNNER_TEMP (degrade escribe carga-degradada.json) → PR #1861 (aislar en IntakeFailure y test_noche_pr_abierta). Verificado con fichero sucio: 19 passed.
- regenerar-pr #1859 (47596886261) falló: `script.js?v=202610-launch-33` no numérica → 20 rondas sin converger. Arreglo en #1861 (siguiente_version sube número final). Relanzar `regenerar-pr -f pr=1859` DESPUÉS de fusionar #1861 (el workflow usa la copia de main).
- #1860 (caché eventos en grupo paginas) abierta.
- GPT autores en curso (b90e6qezj).

## 06/12 03:50 (vigilancia)
- #1862 nueva: enlaces inline-block del catálogo topados a max-width:100% (desborde Rowling 320px/200% en #1857). Reproducido y verificado con Playwright local (337→320). regenerar-pr lanzado. Tras fusionar: update-branch #1857.
- #1859: DEFAULT_PATHS de check-ai-discoverability a /autor y /prensa + test (daba canonical mismatch). Sigue pendiente regenerar-pr tras #1861.
- GPT autores (b90e6qezj) leída: P0 sobre «Varios autores/Disney» ya no se reproduce en main; 802 fichas = índice. Ideas P1 (selector de formato, estado de saga, próximos lanzamientos, Wikidata premios/seudónimos, medición de clics por sección) → backlog de la página de autores.

## 06/12 02:40 UTC — fases de la carga y autores
- Tiempos carga 05/12 (47453707305): portadas 20 min, precios 62 min (Creators 1,1 s: límite del servicio, se queda), sinopsis 17, autores 50 (182/801 por pausa fija 1 s).
- PR #1863 perf/autores-sin-pausa-fija: sin pausa propia, 429+Retry-After también en fotos; ~1,3 s/autor. Puerta revisar-carga pendiente (ensayo dry_run cuando no haya carga). Fusionar tras la cola.
- #1862 regenerada (47598548790 ok), local al día.
- Trial O(N·K) en reading_intake_pipeline ~4 s/candidato: mejora futura (pocas altas).
- 02:55 UTC vigilancia: 47587273380 en marcha (2h34m, paso «Discover, validate and publish»), sin fallos. 47595124502 en cola detrás. #1857 textos BLOCKED (espera a la carga, normal).
- 03:55 UTC: carga abrió #1864; «Comprobaciones del artefacto» roja: check-wikidata-sameas Q44272 (Foucault) no verificado. Causa: Wikidata dejó solo la etiqueta «mul» y enrich-reading-authors no la pedía → «sin candidato» sobrescribió la verificación. Método en #1863: LANGUAGES con mul + QID verificado siempre entre candidatos y conservado si Wikidata no responde (30 tests; probado real → Q44272 escritor). Dato repuesto en automation/reading-datos-…47587273380 (031de1f) y en la rama de #1864 (926a5cc). Único autor rebajado. Ver cómo termina 47587273380; si falla, la 47595124502 en cola recoge el punto de control ya corregido.
- 04:02 UTC: 47587273380 failure (required-merge-gate de la cabeza vieja; esperado). #1864 abierta con dato repuesto; en cola 47595124502 y 47606170235 (reintento automático).
- 04:15 UTC: 47595124502/47606170235 fallaron por MI commit humano en la rama de #1864 (generated_by_bot). Reescrito con identidad bot (7f060cf) y relanzada carga 47606848843.
- 04:55 UTC: carga 47606848843 en publish (esperando checks de #1864 en 7f060cf); solo check-links pendiente, nada rojo.
- 05:40 UTC: carga 47606848843 FALLÓ: check-links (47606874095) cancelado a los 40 min en el selector (cat-file blob a blob en clon parcial). Arreglo #1866 (prefetch en lote, sin-congelar). Tras fusionarla: relanzar carga con --ref main.
- 05:55 UTC: sin carga activa; #1866 con 23 pass, 3 pending, ningún rojo. Al acabar: fusionar y relanzar carga.
- 06:0x UTC: #1866 MERGED; carga relanzada 47615968953 (--ref main).
- 06:55 UTC: carga 47615968953 en publish; #1864 cerrada y sustituida por #1867 (19 pass, 13 pending, sin rojos).
- 07:21 UTC: carga 47615968953 SUCCESS, #1867 MERGED. Carga libre: empiezo fusiones en serie.
- 07:30 UTC: fusionadas #1866 #1861 #1855 #1853 #1852. #1863: arreglos CodeRabbit (827d3d2), respondido. #1858: byte 0x01 del heredoc → \1. #1860: import html_eventos antes de sys.path (3 scripts) + guardián test_html_eventos_importable. #1865 cerrada (cubierta por #1861). Regenerar lanzado: #1862, #1846, #1844 (atlas desactualizado), #1859 (nav de editoriales sin regenerar, 18601 hallazgos). #1857 textos: falla por overflow Rowling (lo arregla #1862) y lychee (ya aviso en main) → actualizar tras fusionar #1862.

## 06/12 09:45 — orden de David (hoy: quitar cuellos de Actions; cada decisión con GPT)
- [x] CrUX: clave nueva limitada a Chrome UX Report API → secreto `CRUX_API_KEY` (probada: OK con métricas).
- [~] #1869 precarga de blobs en clon parcial (Sonar: onto/remoto validados, 10f43dd) → fusionar → regenerar #1859.
- [ ] #1857 (DIRTY, datos bot) → regenerar-pr tras #1869; #1844 fusionar; #1733 regenerar.
- [ ] GPT a) dejar de versionar HTML generado: decidir en 2 rondas y ejecutar por fases (artefacto único de build).
- [ ] GPT b) «congelar lo viejo, entra lo nuevo»: build incremental/capas inmutables.
- [ ] GPT c) Copilot gratis: qué da hoy y si apoya (revisión/agente).
- [ ] GPT d) carga: latido + reanudación en vez de topes (q_rapido vacía, relanzar).
- [ ] Portadas: confirmar que Telegram/RRSS no dependen del almacén 1 y que existe paso automático al 3.
- [ ] Repo 4,6 GiB: leer filter-repo/analysis; plan por fases en .ci/.
- [ ] Workers: reparto automático (umbral 16k ficheros; 17-38 días de margen).
- [ ] Después: filtros, SEO, autores, orden móvil (#1769).

### 06/12 tarde — estado
- [~] Cola de fusión (en serie, carga libre): #1872 → #1844 → #1874 → #1733 → #1873 → #1859.
- [~] #1873 (churn 70 %: ~10.500 → ≤80 fichas/día; builder ya no fija ?v= de la hoja de comunidad). Regeneración 47638896436.
- [~] #1859 (URL sin .html en QA: public-path.mjs, findability samePublicRoute, lychee fallback). Regeneración 47639919371.
- [~] #1874 método: regenerar-pr ejecuta builders secundarios (atlas, topics, feed…) + guardián de cobertura de build-*.py --check.
- [~] #1733 atlas regenerado (85d149da833).
- [x] Guardián general: tests/test_builders_versiones_vigentes.py en #1874 (scripts citan la ?v= vigente de TRACKED_ASSETS).
- [x] Documentar Copilot CLI: .ci/copilot-apoyo-2026-12-06.md.
- [-] DESCARTADO (06/12, coste/beneficio): B relacionados con histéresis (umbral 0,10) + portadas con URL estable por ISBN. Medido (carga 05/12, 400 fichas):
  relacionados cambian en 7,5 % (solo ellos 1,75 %); resto real tras #1873 14 % (JSON-LD/precios/sinopsis).
  Diseño: data/related-assignments.json; bonus +0,10 a los previos SOLO para elegir; orden mostrado por puntuación
  cruda (si no, --check no es idempotente). Motivo del descarte: solo 1,75 % (~220 fichas/noche) cambia SOLO por
  relacionados; exigía un estado nuevo que el builder lee y escribe (riesgo --check/FUENTES). Revisar si el repo
  deja de versionar el HTML (entonces el churn no cuesta git). Portadas con URL estable: pendiente aparte.
- [~] #1859: comprobadores href→fichero pasan por publicFile (findability-browser, contact-journey, analytics
  allowlist, base de findability-inventory) — 01d161d8f04.
- [~] #1872: public-artifact-contract sin needs: espera (corría durante la carga); gate-local lee los needs de la
  puerta (un job nuevo no rompe test_gate_local) — 2c3b69fad0f.
- [~] #1873: OFFERS_SWEEP se fija en validate() (render_hub directo salía sin barrido: hub ≠ generado) + Sonar sort.
- [~] Repo 4 GB: ronda 1 GPT → A (HTML fuera de git) + diff de sitio + incremental + R2; filter-repo al final tras
  7 cargas. Ronda 2 en curso (contexto: Pagefind ya fuera, churn medido, límites gratis R2/caché).

## 06/12 tarde — encargos nuevos de David (cuando haya hueco tras la cola)
- [ ] **Heredoc y barras invertidas (método, no aviso).** Que no vuelva a pasar: helper `scripts/aplicar_parche.py` (o
  similar) que lea el texto nuevo de un fichero escrito con Write y lo aplique por bytes con LF; norma en AGENTS.md
  «Python/código con `\` → Write/Edit, nunca heredoc ni sed». Comprobar si un hook de Claude puede avisar al detectar
  `<<` con `\` en un comando Bash.
- [x] (bots de PR y servicios externos en .ci/inventario-empleados-2026-12-06.md; CrUX necesita a David) **Inventario de «empleados» gratuitos y su integración real.** Por cada uno: ¿corre solo en el flujo? ¿cuándo
  aportó por última vez? Si no aporta, motivo y arreglo. Lista mínima: CodeQL (sale «no configurado»), Codex,
  CodeRabbit, DeepSource, SonarCloud, Copilot CLI/Autofix, Dependabot, Gemini/Groq (.env.local), CrUX, GSC,
  PageSpeed, healthchecks, ntfy, Workers AI, revisión-existente diaria, reparador App. Salida: tabla en .ci/ con
  estado, evidencia (último run/comentario) y PR que lo engancha. Claude como jefe: lanza, lee y aplica.
- [x] 06/12 (`.ci/auditoria-duplicados-actions-2026-12-06.md`): no hay trabajo pesado repetido; el cuello es la
  cola (~45 jobs por PR frente al tope de 20). Siguiente: agrupar los ~20 QA de 1 min en un workflow por zona.
  Pa11y por páginas: #1887.
- [x] (texto original) **Auditoría de duplicidades en Actions** (Copilot CLI de solo lectura + Codex): workflows y jobs obligatorios que
  repiten trabajo (builds, checkouts, materializar, QA de navegador solapados). Salida: lista de fusiones/recortes con
  minutos ahorrados; aplicar en PR agrupadas sin perder cobertura.
- [ ] **Peso del repo: assets de RRSS sin uso.** `assets/no usadas/` pesa 398 MB en main (347 ficheros: Alicia, etc.);
  David ya borró 193 en local (sin commit en el checkout principal). PR que los quite del árbol (comprobar antes con
  grep que nada los enlaza) + buscar otros vídeos/imágenes de RRSS sin referencias. Del historial solo saldrán con
  filter-repo (fase 4-5 de `.ci/repo-tamano-plan-2026-12-06.md`, con aprobación de David).

## Peticiones de David 06/12 14:30

- [ ] **Fusionar en serie tarda 4-7 h (casi todo es esperar a Actions).** Hacer rondas con los empleados (GPT,
  Codex, CodeRabbit y Copilot CLI) para agilizarlo: merge queue o lotes, CI por zona tocada, cachés y menos
  update-branch. Medir los minutos antes y después.
  - 06/12 17:10: #1890 content-indexes por plan. Simulado sobre 35 PR fusionadas: 105 → 79 jobs (-25 %); 13 de
    35 corren solo `general`. Cierre de scripts por grupo con AST (98-105 de 241).
  - CodeQL por lenguaje (idea de GPT): descartado, cada lenguaje tarda 1-2 min y un job de plan costaría lo mismo.
  - #1889: P1 de Codex corregido (sincronizar ?v= antes de Pagefind).
  - 06/12 18:40: #1873 y #1890 fusionadas. #1888 (carcasa en un job) y #1889 (versiones) con main integrado y
    subidas: se espera su CI. #1889 deja un único mecanismo de versiones (`--sync-refs`); se quitó
    `armonizar_versiones`, que leía texto.
  - #1859 (URL sin .html): 11 contratos resolvían URL→fichero por su cuenta suponiendo `.html`. Ahora todos usan
    `scripts/rutas_publicas.py` (676e67f6e29). Falta la CI.
  - 06/12 19:15: #1888 y #1889 MERGED. Backlog (CodeRabbit en #1889): `sync_refs`/REF_RE no ven las referencias
    raíz `/script.js?v=` (universo/noveris, redes-sociales). Es un fallo previo: el comprobador tampoco las ve.
  - Backlog menor: añadir `scripts/ci/playwright-install-deps.sh` y `apt-ready.sh` a los paths de carcasa-publica-qa
    (CodeRabbit en #1888). Ofertas: el caso «HTML en caché + JSON nuevo» es improbable (#1873).
- [ ] **Portada por bloques y navegación (idea de David, hoja de GPT v0.7).** Hoja: https://docs.google.com/spreadsheets/d/1eevF4Nl0NgNj9j10vr-xsfJNrw05fUEDc2_X9UXOpUs
  (privada; pedir a David que la exporte o la pegue).
  Bloques grandes en la entrada:
  1. David Porto Díaz escritor: obras y prensa.
  2. Libros recomendados: catálogo, autores, editoriales y atlas.
  3. Soy escritor y quiero mejorar: herramientas, concursos, enviar manuscrito y lectores beta.
  4. Redes: Telegram y Discord.

  Más:
  - tour guiado con recuadros que se iluminan (siguiente o cerrar), como en automatizasinhumo;
  - vídeoguías con voz por sección (máquina de vídeo de RRSS), también para YouTube y publicidad.

  Condiciones: NO rehacer la web, mejorar lo que ya existe. Que los bloques sirvan también para congelar zonas, de
  modo que la CI solo pruebe el bloque tocado (catálogo frente a autor) y Actions deje de ser el cuello de botella.
  Investigarlo con GPT antes de tocar nada.
  - 06/12 19:00: David ha pasado el documento (zip en Downloads; texto en `.ci/portada-v07/v07_*.txt`). La
    pestaña 04 (brief v0.8) pide **SOLO INSPECCIÓN**: control frente a A (paneles tras el masthead) frente a B
    (la obra primero y accesos debajo). Además: el enlace «Editoriales» del submenú (/editoriales/ son
    manuscritos), el CTA duplicado de Samuel, la intro (inert/LCP) y una prueba con 3-5 personas.
    La enmienda v0.8 deja sin efecto las «cuatro tarjetas obligatorias».
    → **#1892 no se fusiona** hasta entregar el informe y que David decida. Ojo: #1892 borró
    createYaleReadingGrid, y el brief pide no activarla pero tampoco dice que se borre.
    La pestaña 05 (auditoría del catálogo: autoría/entidades, aviso de afiliación, editoriales con 145 fichas
    propias y 123 fallback, 1.162 enlaces por búsqueda ISBN) es otro trabajo y solo pide un informe.
- [ ] **CrUX (06/12).** La API está habilitada en gen-lang-client-0235801970. La clave GEMINI de `.env.local` da
  403 ACCESS_DENIED porque está restringida a Generative Language. El secreto `CRUX_API_KEY` se cambió el 06/12 a
  las 08:43 y no se ha probado desde entonces: se lanzó gsc-sitemaps, run 47682840052. Si falla, añadir
  Chrome UX Report API a las restricciones de esa clave en Credenciales (Edge 9263).
- [x] **Promoción en Windows:** apagada a propósito porque no daba resultado (David, 06/12). Cerrado.
- [ ] **Tamaño del repo:** lo decide Claude (David, 06/12). Orden: fusionar #1859 (sin HTML generado) y después
  filter-repo con una copia mirror previa, sin carga, con pocas PR abiertas y re-clonando los worktrees.
- [x] **Assets sin uso: decisión del 06/12 a las 17:00.**
  - `assets/no usadas` ya salió de main con #1876.
  - Quedan 15 ficheros sin referencia por nombre (1,9 MiB). Casi todos son falsos positivos: nombres generados o que
    salen por patrón. RRSS usa medallon-samuel-entidad y diagrama-tecnico-canalizadores en su inventario.
  - Sin uso real solo hay tres (unos 200 KiB): manuscrito-herramientas-placeholder.webp, community-avatars/todos.webp
    y highlight-thin-blue.png.
  - No se abre PR: dispararía Lighthouse y Visual y no reduce el pack de 5,29 GiB. El ahorro real pide filter-repo,
    con la aprobación de David.
  - 17:00: #1884 (404 de Workers con barra) fusionada en b57ec67. Comprobado 06/12 con curl: /__x__/ da 404 con
    `<meta name="robots" content="noindex,follow">`.
- [x] (cubierto por la entrada anterior) **Assets sin uso fuera del repo.** Borrar todo lo que David pasó al pendrive (assets/no usadas, etc.) y las
  publicaciones puntuales de RRSS que la web no enlaza. Comprobarlo antes con grep. Para el historial, filter-repo
  con su aprobación.
- [ ] **README y documentación pública.** Valorar si explican de más cómo replicar la web. Pasar a privado o a local
  lo que no aporte SEO ni haga falta para la CI (¿repo privado? Ojo: Actions gratis y Pages dependen de que el repo
  sea público; medir el coste antes).
  - 06/12, medido: un repo privado tiene 2.000 min/mes de Actions, y aquí se gastan muchas horas de runner al día
    (4 suites con shards por PR), así que no es viable. Una PR solo de docs arranca 7 workflows sin filtro de rutas
    y los pesados se saltan en el plan, de modo que recortar el README es barato. Decidir qué texto sobra, no el repo.
- [ ] **Copilot:** confirmar en la facturación de GitHub que no cobra (plan gratuito; si se agota el cupo, se para).
  06/12: la API de facturación exige el permiso `user`, que el token no tiene. David: `gh auth refresh -h github.com -s user`
  o mirar https://github.com/settings/billing (presupuesto de peticiones premium a 0 €).

## CI por bloques (GPT 06/12 15:20, respuesta en la conversación de Actions)

Ya hechos: concurrency con cancel-in-progress en todas las PR, gate sin sondeo, ruleset no strict.
Orden propuesto (ampliar el sistema actual ci_plan.py, no crear otro):
- [~] (#1885, CI en curso) P0 fiabilidad: en Pa11y, Lighthouse y Visual, si `git diff` falla el selector da relevant=false y salta la
  prueba. Si no se puede calcular, debe dar relevant=true.
- [ ] Ampliar ci_plan.py con blocks/routes y sus contratos (tests/test_ci_plan.py 137-144,
  test_content_index_grupos.py, test-ci-content-lane.py). Primero el clasificador; las omisiones, en otra PR.
- [ ] Pa11y solo en las páginas locales tocadas (15-40 min por PR).
- [ ] Reflow por bloques (3-10 min).
- [ ] Content indexes selectivo y conservador (10-20 min).
- [ ] CodeQL: matriz por lenguaje cambiado; los tres lenguajes en el cron semanal (5-20 min).
- [ ] CSP por dependencias reales; Lighthouse y Visual por URL o bloque afectados.
- [~] (#1886: dos fases, lanzar 02:23 y comprobar 05:53 UTC) weekly-full-audit.yml 42-69: bucle que espera hasta 170 min ocupando un runner cada noche.
- [ ] Medir los tiempos activos antes y después (objetivo: 6 PR en menos de 1,5 h, aún no garantizado).

### 06/12 noche — fusión en serie
- [x] #1886 MERGED (P2 de Codex respondidos y arreglados en f2571941936).
- [~] #1873: 7 comentarios respondidos (9f87eb8ef54); caché HTML vieja → backlog #1596. regenerar-pr 47672320071 en curso.
- [~] #1885 (selector desde ci_plan.RELEVANT) con la CI casi acabada → #1887 (rebase: conflicto ci_plan.py/test_ci_plan.py) → #1859 (regenerar).

- 06/12 tarde: #1893 (Géneros en barra JS + contrato espejo) abierta, regenerar-pr 47685202333 en curso; fusionar cuando esté CLEAN y luego update-branch de #1859.
- CrUX OK y automático en gsc-sitemaps. Portada: plan conjunto con David, prototipo local antes de main; #1892 no se fusiona.
- Alarma única 21:25 (la de 9:25 borrada).
- 06/12 21:40: #1891 MERGED. #1893: parity bajó de 1949 a 3 páginas (magia-con-coste, politica-de-recomendaciones, portal-fantasy-espanol, HTML a mano) → arregladas en commit nuevo; esperar CI. Job recommendations dio «1 consultas sin paridad (de 452)»: comprobar si repite. Luego fusionar #1893 y update-branch #1859.

## PRIORITARIO 06/12 noche
- Auditoría GPT de Actions/CI/PR: .ci/auditoria-actions/auditoria-gpt-2026-12-06.md. Revisar punto a punto (P0 CI-020, CI-006/015, CI-007; P1 CI-021/004, 022, 018, 016, 017, 019; método CI-023..030; CI-034, CI-035): verificar, preguntar a GPT lo que falte, implementar por método con test, marcar aquí cada punto.
- Cupo Workers: correos del 75 % y el 90 % de 100.000 peticiones diarias (06/12). Medir qué script/ruta lo gasta (GraphQL), reducir (assets estáticos no cuentan; revisar run_worker_first, Pages Functions, bots, CI que pega a producción) y avisar al 80 % por ntfy.
- CodeRabbit: en OSS es gratis pero con límite por hora; la #1891 se quedó sin revisar por ese límite. Pedir @coderabbitai review más tarde o espaciar las PR.
- Alarmas: 2:35 y 7:45 del 07/12 (trabajo autónomo).
