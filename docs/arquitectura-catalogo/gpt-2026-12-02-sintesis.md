# Rondas GPT del 02/12/2026: síntesis y plan (problema = solución)

Diecisiete rondas con ChatGPT (High, con búsqueda web). En cada una se pidieron 3 soluciones por problema, con repos y
documentación actuales, coste y riesgo. Las respuestas completas están junto a este fichero (`gpt-2026-12-02-rNN-*.md`).
Lo que sigue es lo que se adopta. Cada problema lleva su solución estructural y su estado; no hay parches.

| Ronda | Tema | P0 que se adopta | Estado |
|---|---|---|---|
| r01 | Hosting gratis sin el límite de 20.000 ficheros | Workers Static Assets como hosting principal (sin tope de tamaño total; **20.000 ficheros por versión en el plan gratuito** y 100.000 en el de pago, según la documentación oficial del 25/11/2026: de ahí el reparto en varios Workers de unos 9.000) | PR #1709 (modo Workers-principal: `presupuesto_sitio` sin freno). Después, PR de corte (`config/workers-reparto.json` con host principal, noindex false) |
| r02 | ETL nocturno sin PR | Datos aparte del código, publicación desde artefacto, checkpoints reutilizables | En curso: catálogo troceado (#1702) y caché de generados (`.github/actions/materializar`) |
| r03 | CI de PR < 15 min | Medir la ruta crítica; consolidar jobs; CI selectiva por cambios; caché de dependencias; manifiesto de páginas afectadas | Medido (ver informe `.ci/`). #1711 quita tool-tests (70 min, duplicaba la puerta). #1715: Reflow con presupuesto fijo de fichas por run y cursor (K=7 fijo daba 60-70 min por shard en main y crecía con el catálogo; estimado ~22 min constante). Pendiente: offline-tests (0) 23 min y content-indexes 21 min |
| r04 | HTML fuera de git | Git guarda ingredientes (JSON, scripts, plantillas); HTML/sitemap/Pagefind se construyen en el build con caché por hash y contratos de paridad | Fase 5 de `02-rediseno.md`; `materializar_generados.py --asegurar` ya construye si falta |
| r05 | Pruebas de fallos (inyección) | Inyección HTTP en contratos (429/5xx/timeout); recuperación atómica; disco y límites | #1713: el servidor de QA trataba los 429 de Pages como 404; ahora reintenta con Retry-After y guarda la caché entre runs, con contrato por job |
| r06 | SEO del catálogo | Línea base en Search Console; hubs editoriales; control de URLs indexables; enlazado interno; canonical, sitemap y lastmod unificados | #1712: meta description única por ficha (ediciones con el mismo texto → ISBN). Hubs y enlazado: siguiente bloque |
| r07 | Indexación rápida | IndexNow incremental; Search Console API (sitemaps e inspección); sitemaps por mes con índice; lastmod real; noindex del espejo | IndexNow ya se envía en el deploy (`before_sha`); el espejo piloto es noindex. Pendiente: sitemaps mensuales y API de Search Console (necesita que David inicie sesión una vez) |
| r08 | Visibilidad en IAs (GEO) | Acceso de rastreadores de IA en robots; Bing AI Performance; informe generativo de Search Console; URLs canónicas | Hecho: robots.txt ya permite OAI-SearchBot, ChatGPT-User, GPTBot, PerplexityBot, ClaudeBot, Claude-SearchBot y Google-Extended, y enlaza llms.txt. Pendiente: alta en Bing Webmaster (login de David) |
| r09 | Valor único por ficha sin scaled content | Recomendador semántico propio (parecidos y alternativas), datos propios (fechas, premios, Wikidata) | Pendiente; requiere embeddings locales gratis (sin API de pago) |
| r10 | Observabilidad | Healthchecks.io (carga que no arranca); informe JSON + ntfy; reintento selectivo (tenacity); clasificador de errores; cuarentena por registro; verificación de producción | Ya existen la cuarentena por libro (`assemble`) y la verificación de producción (postdeploy). Pendiente: Healthchecks.io (login de David) e informe diario por ntfy |

| r11 | Proceso de textos (libros y autores) | Cola SQLite con clave ISBN + hash de datos + versión del prompt; los hechos mecánicos (páginas, formato, fechas) los escribe Python, no la IA; un verificador separado que no reescribe; un proveedor que falla no para la producción (Groq/Gemini como alternativa; GitHub Models retirado el 30/07/2026 y Mistral sin API gratuita); CI solo de contenido | #1722 cubre el lote atascado (aparcado tras 2 fallos). Pendiente: cola persistente, claves de Groq/Gemini (David) y ruta de contenido en la puerta |
| r12 | Carga y publicación (3-8 h de ingesta a producción) | Medir cola frente a ejecución por job; separar el workflow de datos del de código; lotes persistentes con cuarentena idempotente; publicar un artefacto sin HTML en git (R2 + manifiesto con hashes, activación y rollback); sharding por tiempos; coordinador de fusiones | Sharding por tiempos ya en marcha (intake-qa, #1717). Medición, datos aparte del código y artefacto: siguiente bloque P0 (coincide con r02 y r04). Descartado «pasar pa11y/Playwright a QA local»: la regla es local dirigido y Actions completo |
| r13 | SEO, posicionamiento y monetización | Control de calidad por puntos antes de indexar una ficha (identidad verificada, perfil de lector, enfoque diferencial, comparación con otras obras); órdenes de lectura y sagas; libros parecidos y comparativas; hubs jerárquicos; medir clics de afiliado y visibilidad en IAs; Amazon primero, después Casa del Libro (5 %) | **Premisa corregida:** el sitemap tiene 18.656 URL sin filtros, así que su «A1 eliminar filtros» no aplica. Se adoptan A2 (puerta de indexación), B1/B2 (sagas y parecidos, igual que r09) y la medición de clics |
| r14 | Empleados (bots, revisores, CI) | Un supervisor externo que no compita con Actions (Healthchecks.io + Worker de Cloudflare con cron que mira la API de runs y relanza una vez, con KV para no duplicar); CI por tipo de cambio (datos / código / docs) con el check obligatorio siempre presente; `concurrency` con cancelación en PR; Skip Duplicate Actions solo en pruebas deterministas; revisores con papeles distintos (IA + reviewdog/Ruff reproducible); PR de bots con token de GitHub App para que disparen la CI; ninguna revisión de IA bloquea si la puerta está verde | **Premisa corregida:** las fichas son 17.291, no 1.800. Se adoptan: CI por tipo de cambio y concurrencia (siguiente bloque CI), Healthchecks (login de David). Descartados: CircleCI (otra plataforma que mantener) y cola de fusiones nativa (repo personal; la cola propia de `carga_en_curso` ya cubre el orden) |
| r15 | Autores y Core Web Vitals | Ficha de autor que responde «por dónde empezar», sagas y orden, qué leer después (datos de Wikidata por QID guardado, BNE y Open Library como evidencias; la IA solo redacta sobre evidencias); autores en tres estados (sin página / noindex fuera del sitemap / indexable); lastmod solo cuando cambia el contenido; `WebPage` + `Person` con `@id` estable enlazado desde cada `Book`; portadas fuera de pantalla con `loading=lazy` y dimensiones reales; `content-visibility` en tarjetas; filtros globales con Pagefind | Se adoptan el umbral de tres estados para autores nuevos y el `@id` estable (junto a la puerta de indexación de r13); evidencias Wikidata/BNE/Open Library para los textos de autor (cola de r11). Primero se mide el hub con Lighthouse antes de tocar carga de imágenes |
| r16 | Estabilidad durante un mes | SLO por frescura, cobertura y corrección, no por workflows verdes: una fila por noche en D1, creada por un vigilante externo (Worker Cron que relanza una vez + Healthchecks.io + Telegram, aunque GitHub no arranque) y manifiesto `/ops/catalogue-status.json` en producción; caos con pytest/RESPX (429/503/JSON roto/ENOSPC) y workflow semanal que mata el proceso a mitad y reanuda sin duplicados; idempotencia (`book_jobs` por hash con lease, cursor tras guardar la página, publicado solo si se verifica); CI por tipo de cambio (PR de datos de 34 a unos 3 workflows; Lighthouse/pa11y global semanales); el PC y ChatGPT fuera de la publicación; alerta de capacidad de Cloudflare a 18.000 ficheros | Objetivo: 30 noches seguidas sin intervención. Descartados Airflow, Prefect, Kubernetes y Temporal |
| r17 | Monetización | Medir antes que nada: clics de afiliado por ISBN, tienda y posición con un Worker + D1 (gratis, 100.000 filas/día; el enlace no depende de la medición); segunda tienda (Casa del Libro por Awin, 5 % y 30 días de atribución frente a las 24 h de Amazon) cruzada por ISBN desde su feed, sin peticiones por libro; título y portada del catálogo enlazan a la ficha interna; ~15 listas con intención de compra (sagas en orden, parecidos a, novedades del mes, regalo) desde un manifiesto, no combinaciones automáticas; afiliación de audiolibros; patrocinios editoriales y newsletter en Brevo | Se adoptan: medición Worker + D1 (P0, sin tocar la carga), enlace interno desde el catálogo y listas por manifiesto (coinciden con r13 B1/B2). Casa del Libro/Awin y audiolibros necesitan el alta de David. Descartados por ahora: publicidad (Ezoic pide 250.000 usuarios; Journey no cubre España; AdSense da poco con este tráfico), Plausible (otro servidor) y comparador en tiempo real |

## Decisiones de fondo

- **El peso es HTML, no imágenes.** Las portadas y fotos de autor ya viven en los repos de portadas
  (`data/reading-covers-store.json`, append-only). El freno de 850 MiB medía HTML generado. La solución es
  Workers Static Assets (#1709); la solución definitiva, sacar el HTML de git (r04).
- **Toda dependencia remota de la QA respeta el límite del servicio.** Se lee el Retry-After del servicio y no
  hay topes propios. Los datos que se repiten entre runs se guardan en caché (#1713).
- **Los `workflow_run` solo corren en main** (#1710 + `tests/test-workflow-run-solo-main.py`). Las 4 alertas de
  CodeQL que quedan son falsos positivos (CodeQL no modela el filtro de rama). Se descartaron con esa
  justificación.
- **Ninguna PR repite la batería de la puerta** (#1711 + guardia en `test-required-merge-gate-coverage.py`).

## Sitemap: límite de 50.000 URLs (resuelto en #1716)

`sitemap.xml` era un único urlset con 18.656 URLs y el protocolo admite 50.000 URLs o 50 MB por fichero. Con #1716
pasa a ser un **índice** con 30 hijos por grupo (`sitemap-paginas.xml`, `sitemap-autores.xml`,
`sitemap-editoriales.xml`, `sitemap-libros-a.xml` … `-z`, `-num` y `-otros`). Un grupo que pase de 40.000 URLs o
40 MB se trocea solo en `-2`, `-3`…, sin ningún tope que frene la carga.

- Hay un lector único por lenguaje: `scripts/sitemap_urls.py` y `qa/sitemap-urls.mjs`. Los consumidores que leían
  `sitemap.xml` a mano pasan a usarlos.
- Un contrato (`tests/test_sitemap_lector_unico.py`) falla si alguien vuelve a parsear `sitemap.xml` por su cuenta.
  Al trocearlo, seis tests aprobaban en falso leyendo solo los 30 hijos.

## QA que no escala con el catálogo (resuelto en #1717)

Parity (4 fragmentos) y reflow (8) tenían el número de fragmentos fijo, y cada carga acercaba cada fragmento a su
corte: parity se canceló a los 15 min en #1711. Ahora un job `plan` calcula los fragmentos a partir de las páginas del
commit (`scripts/reparto_fragmentos.py`, el mismo patrón que `reading-intake-qa`). Un contrato impide volver a fijar
`SHARD_TOTAL` a mano.

## Lo que necesita a David (una vez, abriendo Edge)

- Search Console: API de sitemaps e inspección (cuenta de servicio o OAuth).
- Bing Webmaster Tools: alta y AI Performance.
- Healthchecks.io: cuenta gratuita para el latido de la carga.
- Groq y Google AI Studio: una clave gratuita de cada uno para que los textos no dependan solo de la web de ChatGPT (r11).

## Rondas 18-21 (02/12 tarde): build, recomendados/autores, Actions, hosting

Respuestas completas en `gpt-2026-12-02-r18-build.md`, `-r19-recomendados-autores.md`, `-r20-actions.md` y
`-r21-hosting.md`. Coinciden en el diagnóstico: el cuello no es el código, es **cuántas veces se construye y se
prueba lo mismo**.

| Ronda | P0 que propone | Estado |
|---|---|---|
| r18 | QA por impacto (25-50 min/PR); no repetir CI por avances de main; build único compartido (artifact); sacar los 850 MB de HTML de git | QA por impacto: #1724 (plan por job) y #1717. Resto pendiente |
| r19 | GA4 con eventos; identidad de obra/ISBN; orden de lectura y sagas; plantilla nueva de autor | Pendiente (prioridad: recomendados y autores) |
| r20 | Línea base de consumo; planificador + check agregador (34 → 4-5 jobs en PR de datos); quitar update-branch en cascada; consolidar las PR nocturnas | Línea base: `scripts/consumo_actions.py` (rama `ci/consumo-actions`). Planificador: #1724 |
| r21 | Consolidar piloto Workers (particiones ~9.000, 404 reales, equivalencia con Pages); publicación incremental antes de 25.000 páginas; menos invocaciones al router | #1709 (primario con vuelta atrás duradera) |

### Línea base medida (7 días hasta el 02/12 19:00 UTC)

946 runs, 63.153 min de reloj, **378 cancelados (40 %)**, 23 fallidos. El primero es «Required merge gate» en
pull_request: 44 runs y 5.878 min. Parte de ese tiempo es el job «Espera a la carga», que **ocupa un runner sin
hacer nada** hasta 330 min mientras dura una carga: con 15 PR abiertas son 15 de los 20 huecos parados. Siguiente
paso: medir por job (`--jobs`) y, si se confirma, cambiar la espera por un check que falle rápido y se relance
cuando acabe la carga, en vez de bloquear un runner.

## Rondas 22-25 (02/12 noche): fallos latentes, workflows, SEO para IAs

| Ronda | Qué propuso (verificado) | Qué se hizo |
|---|---|---|
| r22 | Fallos que aún no han salido en la carga: E2BIG al pasar listas largas por argumentos, ficheros de más de 80 MB que GitHub rechaza, JSONL cortado a mitad de línea, estado de runs leído sin paginar | #1727 |
| r23 | Matrices dinámicas en vez de jobs fijos; intake fuera de las PR; vía rápida de contenido en recommendations | #1728 |
| r24 | `sameAs` del autor solo con autoridades (Wikidata, VIAF, BNE); las editoriales pasan a `citation` | #1731 |
| r25 | Pages sin deploy no cuenta como publicado; `gh api` con plazo; cabeza de la PR releída tras update-branch; checkpoint antes de `follow_main` | #1730 |
| r26 | Corte a Workers: hoy NO-GO. Verificados y arreglados: no borrar rutas de otros Workers del mismo host (T04), artefacto obligatorio (T05), plazos para reponer el DNS (T07). Descartados T03, T09 y T10 | #1709 (absorbe #1729) |
| r27 | SEO/GEO: el auditor IA no cubría las familias del catálogo y en CI solo miraba robots.txt. Lo demás pasa a la lista de pendientes | #1735 |

Además, de la línea base de consumo: la puerta con carga en marcha falla rápido y el segador la relanza al acabar
(#1732), en vez de tener un runner parado hasta 330 min.
