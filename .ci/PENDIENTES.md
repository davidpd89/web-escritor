# Pendientes vivos (web-escritor)

Lista única que sobrevive a los compact. Se lee al retomar y cada tarea se marca al cerrarla, con su PR o su prueba.
Leyenda: `[ ]` pendiente · `[~]` en curso o esperando a la CI · `[x]` hecho y comprobado.

## Peticiones de David (01-02/12): estado de cada una

Prioridad (02/12 12:52): libros recomendados y autores al 100 %; editoriales al final.

- [~] Fusionar #1678, #1671, #1679 y #1680 (update-branch de una en una). Revisar las cargas 46673549644 y la de las 00:17 UTC, la PR de datos #1694 y el almacén portadas-2.
- [~] Trocear `data/reading-catalogue.json` (48,6 MB): #1702, pendiente de update-branch después de #1710.
- [~] Límite de 20.000 archivos de Cloudflare sin pagar: r01 → Workers Static Assets como hosting principal (#1709) y luego la PR de corte.
- [x] 10 rondas GPT con 3 soluciones y repos cada una: r01-r10 en `docs/arquitectura-catalogo/gpt-2026-12-02-*`.
- [~] Más rondas cuestionando cada proceso (máx. 2 a la vez en el 9261): r11 textos (hecha) · r12 carga y publicación · r13 SEO y monetización · r14 empleados · r15 autores y CWV (hechas, en la síntesis) · r17 monetización (hecha) · r16 testeo de un mes y vigilancia, r18 build y r19 recomendados y autores (en curso).
- [ ] Testeo intenso hasta tener un mes de carga estable sin intervención: inyección de fallos (r05, #1713) y contrato de estabilidad diario.
- [~] Fallos nocturnos que no se repitan: #1722 (pestaña registrada y lote atascado apartado); DOM de ChatGPT arreglado en RRSS 28e5fb1e.
- [~] SEO y contenidos: #1712 (description única), #1716 (sitemap). Hubs, enlazado y umbral de indexación según r13.
- [ ] Search Console y Bing en el puerto con sesión iniciada: API de sitemaps e inspección, alta en Bing y AI Performance.
- [~] Empleados (bots y revisores): Codex sí tiene cupo (pedir `@codex review`); CodeRabbit en cola serie (vigilante). Ronda GPT nueva sobre bots gratuitos que añadir.
- [x] Disco lleno en el checkout (02/12): 22 worktrees pasados a checkout parcial (sin `recomendaciones/`, `pagefind/` ni `assets/reading-covers/`) → de 15 a 34 GB libres. `scripts/worktrees.py nuevo|ligero|limpiar`: los nuevos nacen parciales (576 MB y 6.700 ficheros frente a 1,3 GB y 46.000) y `limpiar --borrar` quita los de PR MERGED/CLOSED sin cambios. Usarlo siempre en vez de `git worktree add`.
- [~] Vetar «El camino correcto de la vida» y Ediciones Gerbe sin tumbar cargas: #1719. P1 y P2 de Codex arreglados en 20ad56a (campo no texto; versión restaurada por la cuarentena también vetada) y contestados.
- [ ] Monetización: rondas GPT (r13 punto e) y aplicar lo que salga.
- [~] Textos únicos para libros y autores nuevos (GPT y APIs): bucle nocturno vivo. r11 propone una cola SQLite con clave idempotente, APIs gratuitas (Groq, Gemini; GitHub Models retirado el 30/07/2026, Mistral sin API gratuita), los hechos mecánicos en Python y no en la IA, verificador separado y CI solo de contenido. Ver `gpt-2026-12-02-r11-textos.md`.
- [ ] Usar repos públicos probados en vez de desarrollos propios (regla de todas las rondas).
- [ ] Editoriales: aparcado por decisión de David hasta que libros y autores estén al 100 %.

## P0: tiempos de CI y salir del bucle de 3 h

- [~] **Plan por job (#1724, 02/12)**: un job `plan` ligero (solo `scripts/`) decide antes de arrancar runners si reflow, pa11y, lighthouse y visual corren y con cuántos shards. PR de docs/scripts: 0 runners pesados (antes 14). Contenido: reflow 1, pa11y 1, sin lighthouse. Código: reflow 4 shards con franja K=60 (antes 8 × ~65 min ≈ 8,6 h de runner por PR). main y la nocturna siguen completas. Plan caído = suite completa. 14 tests nuevos + 5 suites de CI existentes en verde. Falta: CI de la PR y comprobar en la siguiente PR de docs que salta.
- [ ] P0 de r18/r20 aún sin hacer: build único compartido entre jobs (artifact); consolidar las PR nocturnas de datos; sacar el HTML generado de git (r04/r18).
- [~] Línea base de consumo (P0 r20): `scripts/consumo_actions.py` (rama `ci/consumo-actions`). 7 días: 946 runs, 63.153 min de reloj, 40 % cancelados. Falta PR y el desglose por job.
- [~] **#1732** «Espera a la carga» falla rápido con carga en marcha (antes ocupaba un runner hasta 330 min por PR) y el segador relanza con `--failed` las puertas que cayeron en la espera. 44 tests. Falta: CI, revisores, y comprobar en la primera carga que relanza.
- [ ] 02/12: dos caídas de Actions (mañana y desde las 17:42 UTC, «Incident with Webhooks and Actions», major outage); la cola de 40-127 runs de la tarde fue la caída, no el tope de 20. Run fantasma 43671627810 sin cerrar: anotado, no se toca.
- [ ] P0 de r21 (hosting): consolidar el piloto de Workers (particiones de ~9.000, 404 reales, equivalencia HTML con Pages); publicación incremental con manifiesto antes de 25.000 páginas; menos invocaciones al router (estáticos, Pagefind y CSS directos). Recomendación final: Static Assets repartidos + router mínimo, 0 €/mes hasta ~100.000 URL.
- [ ] Backlog: DeepSource Python falla en todas las PR (no obligatorio); `retired_pages` con complejidad 22.

- [ ] PR de textos (21 h): 34 jobs y unos 200 min de cómputo (#1706: content-indexes 28, recommendations 26, offline-tests(0) 24, puerta 21). Una PR que solo trae `data/reading-texts*` no debería pasar los tests de código; hace falta una ruta de contenido dentro de la puerta (r11 §8A), con los tests elegidos según los ficheros que leen.

- [x] 02/12 13:30: los python-tests «fallidos» de #1709-#1718 son runs de tool-tests **cancelados** (no hay ningún test rojo). Los quita #1711. Cola: 94 en espera y 12 en curso.

- [~] content-indexes en 3 grupos paralelos (#1718); bajaría de unos 30 a unos 12 min.
- [~] #1711: el test de lotes dependía de tool-tests.yml y daba 0 lotes; ahora usa un workflow sintético (93d8d6c4dec). 02/12 12:20: había 116 runs en cola por «Tool engine tests» (unittest de toda la batería en serie, sin timeout, 3 h por PR). Cancelé 9 de esos runs, que no son obligatorios ni los espera la puerta. Al fusionar #1711 desaparece.
- [~] Fragmentos dinámicos de la QA con un job `plan` (#1717).
- [~] `repair_classification` cuadrática (reconstruía `libro_categorias` por cada libro reparado): 20,8 s → 3,9 s con `RelEdits`, resultado idéntico (también perturbado: 43,8 → 4,4 s, 3.198 reparaciones). Misma rama que el test de navegación. Mismo patrón pendiente de valorar en `catalogo_amazon.py:1698`, `reading_quarantine.py:200/263/267` y `reading_intake_pipeline.py:817`.
- [~] offline-tests de reading-intake-qa: el trozo 0 tarda 24 min y es **un solo módulo** (`test_reading_catalogue_navigation_ux`). Un test (`test_price_sort_and_filter_are_per_format`) tardaba 18,5 min porque buscaba cada libro con una regex sobre el HTML de todas las páginas (cuadrático). Ahora indexa las tarjetas en una pasada (rama `perf/test-navegacion-lineal`). Es el único test con este patrón.
- [x] ¿Quitar reading-intake-qa de la PR de textos? **No.** La lanza el publicador (`publish-reading-refresh.py`, workflow_dispatch) y 58 de sus módulos validan el `data/reading-catalogue.json` real, que la PR de textos rederiva. La ruta crítica real son content-indexes (#1718) y recommendations (#1713).
- [ ] Analizar con datos por qué un cambio tarda 3 h: run a run, colas frente a ejecución y reintentos.
- [ ] Sacar el HTML de git (P0 de GPT). Manifiesto de afectados, caché de lychee y ntfy.

## Contenido y catálogo

- [~] Vetados: «El camino correcto de la vida» y Ediciones Gerbe (`data/reading-vetados.json`, #1719). Tests locales de vetados y cuarentena en verde; `test_reading_quarantine.py` lanza la batería entera y se deja a la CI. Tras fusionar, la carga los pasa a borrador. Hay que comprobar que las fichas desaparecen.
- [~] Textos únicos de libros, autores y editoriales nuevos (GPT y APIs).
  - [x] Detector de respuestas de ChatGPT roto el 02/12 (el DOM pasó a `[data-dil-response]`): esperaba 1.500 s con la respuesta en pantalla. Arreglado en RRSS 28e5fb1e (`tools/chatgpt_consult.py`): selector nuevo, lectura del backend si ningún selector la ve, y el backend ya no devuelve la respuesta anterior. La tarea nocturna `web-escritor-textos` (libros) murió por esto a las 04:20 con RuntimeError; esta noche ya carga el arreglo: comprobar `bucle.log` el 03/12.
  - [~] #1722: (1) `chat()` registra su pestaña con `register_owned` y la olvida al acabar: el `close_if_idle` de otro proceso en el mismo Edge cerraba el navegador a media respuesta (autores con TargetClosedError en bucle, 02/12). (2) Un lote que falla 2 veces seguidas se aparta hasta el final de la sesión (el 02/12 se repitió el mismo lote de 00:05 a 04:20). Tests 5/5 en verde (2 rojos sin el arreglo).
  - Editoriales: **aparcado por decisión de David (02/12)** hasta que libros y autores funcionen al 100 % y automatizados; luego se adapta su visualización como la de los otros. #1721 queda abierta (no rompe nada) y se fusiona al final. `bucle_fichas.py` solo corre autores.
  - Autores: 798 pendientes. Bucle en marcha (`bucle_fichas.py`, 9261, perfil `.edge-gpt-9261` vía `RRSS_CHATGPT_EDGE_PROFILE`, para que al reabrirse no use el perfil de libros). Guardados el 02/12: jane-austen, george-orwell, j-k-rowling, stephen-king.
  - Libros: no relanzado a mano el 02/12 porque hay una publicación del usuario en curso; la tarea de las 00:05 ya carga el arreglo del detector. Comprobar `bucle.log` el 03/12.
  - Altas nuevas: los bucles toman primero los pendientes; falta enlazarlos a la carga nocturna.
- [ ] Tras #1712 y #1713: relanzar los textos de #1706.

## Hosting

- [~] #1716 sitemap índice: el smoke de staging sigue `/sitemap.xml` y comprueba cada hijo (PASS staging y producción; detecta un hijo 404 en local). Hallazgos de CodeQL/Sonar corregidos (doble decodificación, comparación exacta de URL, asserts de nulos, NOSONAR del espacio de nombres XML).
- [~] Workers como primario (#1709). Después, una PR de corte con `config/workers-reparto.json`.

## Revisiones

- [~] #1713: CodeRabbit (02/12 15:30) vio que las partes de pa11y y reflow compartían clave de caché; arreglado con `parte` y test que lo exige en todo job con matriz, más Retry-After con fecha y plazo por intento (0726cca4cae). Backlog: guardar la caché también si la QA falla o tras acierto exacto con portadas nuevas.
- [ ] CI por tipo de cambio (r14): datos / código / docs, con el check obligatorio siempre presente; `concurrency` con cancelación en PR.

- [x] CodeRabbit no revisa solo (el repo tiene menos de 10 estrellas): se comenta `@coderabbitai review` en cada PR. Pedido en #1709-#1718 el 02/12.
- [x] P2 de Codex: en #1709 (tope frente a sitio lleno, test del corte) y en #1716 (URLs repetidas en el sitemap) arreglados; en #1713 ya estaba arreglado.
- [ ] Automatizar la petición a CodeRabbit al abrir la PR. Hay que comprobar si atiende un comentario hecho por un bot.

## Fusiones en serie

Orden: #1711, #1710 (después update-branch de #1702), #1712, #1713, #1722, #1709, #1714, #1715, #1716, #1717, #1718, la PR de vetados (#1719), la de metas (#1720) y, al final, la de textos de editorial (#1721).
Antes de cada una: `carga_en_curso.py`, leer los revisores y comprobar que queda MERGED.

## Visibilidad e ingresos

- [x] Search Console (9263, 02/12): 7.785 indexadas y 3.255 sin indexar (1.744 rastreadas sin indexar + 1.502 descubiertas, casi todas fichas de libro: falta texto propio). Los 5 noindex y el 404 son intencionados. Sitemap con 18.656 URLs leído hoy. 5.896 clics en 3 meses. La sugerencia de Shopping no aplica (somos afiliados, no vendedores).
- [x] Bing (9263): 136 clics y 2,9 mil impresiones. Avisos: pocos enlaces entrantes y metas cortas.
- [~] Metas cortas (Bing): PR #1720. Autores 611→0, editoriales del catálogo 71→0 y directorio de manuscritos 2 de 150 (por debajo de 110 caracteres). Tests de builders e idempotencia OK. Falta: CI, CodeRabbit (en cola) y fusionar.
- [ ] Contenido único (ronda GPT 02/12 hecha). Plan: P0 auditoría de indexación por API (URL Inspection, ~2.000 consultas/día → ~9 días para todo); P0 toda alta nueva (libro, autor, editorial) sale con módulo propio validado + enlaces internos antes de entrar al sitemap prioritario; P0 enlazado bidireccional libro↔autor↔editorial↔género y sin huérfanas; P1 enriquecer las 3.246 no indexadas con BNE/Wikidata/Google Books/Open Library; experimento 4×200 (control / contenido / enlaces / ambos) medido a 7-14-28-56 días.
- [ ] API de Search Console (URL Inspection) para medir la indexación por tipo de ficha sin navegador. Revisar AI Performance de Bing.
- [ ] Monetización (ronda GPT 02/12 hecha). P0 David: alta en Awin y solicitud Casa del Libro (5 %, cookie 30 d) y Fnac; Kobo también. P0 yo: módulo de enlaces comerciales por ISBN junto al de Amazon (cuando haya IDs de afiliado). P1 kit editorial + directorio PRO vendidos en Payhip (sin cuota) — pendiente de la decisión de David sobre pagos. P1 newsletter Brevo segmentada lectores/escritores + Adtraction. P2 AdSense con un bloque manual.
- [x] Rondas GPT r12 (carga) y r13 (SEO y monetización), guardadas en `docs/arquitectura-catalogo/` el 02/12. En r13 la premisa estaba mal: el sitemap tiene 18.656 URL y no 243.000, así que no hay filtros que quitar.
- [~] r14 (empleados y bots gratuitos) y r15 (páginas de autor y Core Web Vitals) lanzadas a las 15 h del 02/12. Las respuestas se escriben en `scratchpad/r14-empleados-resp.md` y `r15-autores-cwv-resp.md`.
- [ ] Puerta de indexación por puntos (r13 A2): una ficha entra en el sitemap prioritario solo si tiene identidad verificada, perfil de lector, enfoque diferencial y comparación con otras obras. Se aplica a las 17.291 fichas.
- [ ] Órdenes de lectura y sagas, y «libros parecidos» con comparativa (r13 B1/B2 y r09).
- [ ] Medir los clics de afiliado: evento por enlace con tag, contado en un Worker.
- [ ] Más rondas: testeo intenso de un mes, cola SQLite de textos, ruta de contenido en la puerta.

## Cola antigua

- [x] 02/12: #1698, #1680 y #1645 fusionadas. #1638 cerrada (#1637 ya traía la misma guarda como `test_scripts_sin_salida_al_importar.py`). No tocar #1563.
- [~] #1634 (pasada de código + bisección): main fusionado 02/12; el hijo de la puerta usa `load()` de main y `no_cargo` reconoce «no carga: SystemExit». 83 tests propios en verde. Falta CI, revisores y ensayo `dry_run`.
- [x] #1392 (tres estados, Fable R4-5): main ya lo cubre con otro diseño (degradado/aplazado, `anotar_fallo` con firma estructurada de `ReglaRota` y `ValidationError`, sin reintento de deterministas). Se rescata `test_workflow_claves_duplicadas.py` en #1714 (actionlint solo informa). Pendiente de valorar: un fallo de código (TypeError, AttributeError) fuera de reglas y tests se sigue reintentando a ciegas hasta MAX_FALLIDOS; R5-12 lo clasificaba por etapa sin leer el texto.
- [ ] #1679 y #1636.
- [ ] Backlog: la caché de portadas se pierde si la QA falla (#1713); el gate se repite por eventos `edited`; Tool engine tests rojo en #1698 sin relación; DeprecationWarning por `'\/'` en un script analizado por `test_scripts_sin_salida_al_importar`.
- [ ] r17 monetización, P0: Worker + D1 de clics de afiliado (ISBN, tienda, posición) sin tocar la carga; título y portada del catálogo a la ficha interna; 15 listas por manifiesto (sagas, parecidos, novedades del mes, regalo).
- [ ] r17, login de David: alta en Awin (Casa del Libro, Fnac, Abacus) y audiolibros (Audible, Storytel, Nextory).

## 02/12 tarde (tras compact)

- [~] **#1730** (r25): deploy de Pages sin job deploy no cuenta, `gh api` con plazo, espera a la cabeza tras update-branch, checkpoint antes de follow_main. Falta: ensayo 46952283824 (en cola), CI y revisores.
- [~] **#1731** (SEO r24): sameAs del autor solo con autoridades; editoriales y reseñas a `citation`. Falta: CI y revisores.
- [ ] Decisión de David: el título de la tarjeta lleva a Amazon (contrato «punto 15»); llevarlo a la ficha propia ayudaría al SEO pero resta clics.
- [ ] Backlog r25: 08 (borrados de rutas enteras fuera del checkpoint), 09 (`_git` sin `check` en materializar_generados).
- [ ] Backlog: grupo de concurrencia `reading-catalogue-unfreeze` para `descongelar` del segador (cron horario + workflow_run pueden solaparse); intervalo de sondeo del publicador.

## 02/12 noche: r26 (corte Workers) y r27 (SEO/GEO)

- [~] **#1709** (Workers primario): absorbe #1729 (cerrada). r26 T04/T05/T07 aplicados en e4c3ea7bb14. Falta: CI verde, fusionar y la PR del corte. **Avisar a David del DNS antes del corte.** Después, #1733 (tope 850 MB).
- [ ] Backlog r26: T02 (no soltar el registro DNS hasta pasar el smoke; rollback automático si falla), T14 (smoke con una muestra por prefijo), T11/T12 (tildes y mayúsculas en rutas), T15 (fragmentos viejos de Pagefind), T13 (aviso de capacidad de rutas por debajo de 1000), T01 (conciliar con el DNS real).
- [~] **#1735** (r27): auditor IA con hubs del catálogo y `--site-root --strict-pages` en CI.
- [ ] Propuestas r27 (contenido y SEO, sin hacer):
  - 30 guías «libros parecidos a X»;
  - páginas estáticas de editorial por género (ahora los filtros usan #);
  - estadísticas propias del sector;
  - benchmark con 150 consultas neutras;
  - entidad obra/edición;
  - bibliografías de autor;
  - `related_books` con mismo público y tipo;
  - `@id` en `Book.author`;
  - comprobación semanal de las fuentes editoriales;
  - medir el tráfico que llega desde las IA: CTR de búsqueda generativa en Search Console (desde el 01/12) y AI Performance en Bing.
- [ ] Groq: David inicia sesión en console.groq.com (Edge 9261) para crear la clave. Gemini ya tiene clave gratuita; ningún workflow la usa todavía.

