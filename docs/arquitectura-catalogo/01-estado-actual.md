# Catálogo de lecturas: arquitectura actual (estado a 2026-11-06)

Documento de trabajo para rediseñar la ingesta. Lo leen personas y modelos (Claude, GPT/Codex) con acceso a este
repositorio. Cada afirmación lleva su fuente (fichero, run de Actions o comando). Las cifras son medidas reales; lo
no medido se marca **[sin medir]**. Commit de referencia: `5c64209e72` (main). Revisión 3: incorpora la revisión de GPT/Codex del 2026-11-06.

Objetivo de negocio (David): web al día cada noche con **todas** las novedades editoriales de hoy, mañana y los
próximos días; después, relleno hacia atrás. El mismo modelo se aplicará luego a autores, editoriales, atlas
literario y concursos, así que la arquitectura debe ser genérica (ficha + plantilla + validación + publicación).

---

## 1. Resumen en cinco líneas

1. Un único job de Actions (`reading-catalogue-sync.yml`) hace todo en serie: buscar, enriquecer, construir HTML,
   probar, abrir PR, esperar ~12 workflows, fusionar y esperar el despliegue.
2. La PR no lleva solo datos: lleva **cientos o miles de ficheros generados** (HTML de fichas e índices + Pagefind).
3. Ese HTML dispara la batería de calidad de una PR de código (reflow 8 shards, pa11y, lighthouse, visual, etc.).
4. Si algo falla **antes de abrir la PR** (tests de `assemble`, política de rutas, `git diff --check`), el lote de
   datos aceptados se pierde; la caché HTTP y los pendientes sí sobreviven. Si falla **después**, la PR se reanuda o
   se traslada (`carry`), pero vuelve a pagar toda la CI.
5. Resultado: **7 de 20 ejecuciones con éxito**, mediana 63 min (máx. 134), ~380 min de runner por carga, Actions
   saturado todo el día y ~843 libros publicados en una semana.

---

## 2. Piezas y datos

### 2.1 Datos fuente (lo que de verdad importa)

| Fichero | Contenido | Notas |
|---|---|---|
| `data/reading-catalogue.json` | 843 libros publicados: ficha, autores, categorías (`libro_categorias`), formatos de compra con precio | Un solo JSON monolítico: cualquier carga lo reescribe entero y choca con cualquier otra PR que lo toque |
| `assets/reading-market.json` | `offers` (precios) y `ratings` (141 valoraciones: 134 Goodreads, 7 Hardcover) | Valoraciones con `caduca_en` |
| `data/reading-authors.json`, `data/reading-publishers.json` | Autores y editoriales del catálogo | |
| `data/reading-intake-state.json` | Estado de la ingesta: ISBN vistos, pendientes con reintento, aplazados 180 días | Los publicados no se releen, **salvo** 2 fichas >7 días, 4 pendientes vencidos y 6 sinopsis antiguas por ejecución (`reading_intake_pipeline.py:292-315,431-449,524-530`) |
| `data/reading-quarantine.json` | Libros apartados por dato malo (`scripts/reading_quarantine.py`) | Funciona: un libro inválido sale del lote o vuelve a su versión anterior sin pararlo (`refresh-reading-catalogue.py:243-251`). Lo que tumba lotes son fallos de build/CI, no de libro |
| `data/reading-texts/` | 419 textos propios ("orientación") de 843 libros | Generados **fuera** de la ingesta (ver 3.6) |
| `assets/reading-covers/` | Portadas WebP, 56 MB | Versionadas en git |
| `data/reading-intake-config.json` | Fuentes, cupos, ventanas (`lookback_days` 365, `preorder_days` 180, `max_new_books` 200, `max_requests` 1200, `request_delay_seconds` 1.5) | |

Fuentes configuradas (`sources`): penguin-es (6 índices), planeta-es (14), anagrama-es, nordica-es, duomo-es,
periferica-es, amazon-novedades (radar → todostuslibros), todostuslibros-altas (sitemap).

### 2.2 Ficheros generados que hoy se versionan en git

| Ruta | Ficheros | Generador |
|---|---|---|
| `recomendaciones/**` | 1 787 | `scripts/build-reading-catalogue.py` (fichas, hub, páginas `pagina/N`, autores, editoriales) |
| `pagefind/**` | 2 065 | `scripts/build-pagefind-index.py` |
| `editoriales/**`, `editoriales-sitemap.xml` | | `scripts/build-editoriales.py` |
| `sitemap*.xml`, `mapa-del-sitio/index.html` | | `scripts/build-sitemap.py` |
| `assets/page-order.generated.js`, `data/content-registry.json` | | `scripts/build-page-order.py` |
| `assets/pinterest/feeds` | | `scripts/build-reading-pinterest-rss.py` |
| shell de páginas | | `scripts/build-site-shell.py` |

Una carga de 102 libros (#1192) tocó **485 ficheros**; la de #1194 tocó **3 432**. Casi todo es HTML derivado.

### 2.3 Código

| Script | Líneas | Papel |
|---|---|---|
| `scripts/refresh-reading-catalogue.py` | 319 | Orquestador: `refresh()` → `ingest` → `market_refresh` → `follow_main` → `assemble` |
| `scripts/reading_intake_pipeline.py` | 796 | Ingesta editorial: índices → fichas → validación → catálogo |
| `scripts/reading_editorial_sources.py`, `reading_generic_source.py`, `reading_planeta_source.py`, `reading_ttl_source.py` | ~1 100 | Lectores por editorial/fuente |
| `scripts/reading_amazon_market.py` | 745 | Creators API (precios), formatos y portadas desde la página de Amazon |
| `scripts/reading_ratings_refresh.py`, `reading_goodreads.py` | 500 | Valoraciones: Goodreads público, Google Books, Hardcover |
| `scripts/build-reading-catalogue.py` | 1 428 | Valida y pinta todo el HTML del catálogo |
| `scripts/publish-reading-refresh.py` + `publish-radar-refresh.py` | | Abre/espera/fusiona la PR y espera Pages |
| `scripts/reading-texts.py` | 823 | Textos con ChatGPT web por CDP (equipo local) |
| `scripts/reading-amazon-audit.py` | 220 | Auditoría local de fichas de Amazon (formatos, portadas) |

---

## 3. Flujo actual paso a paso (`reading-catalogue-sync.yml`)

Programación: `cron 0 0-5 * * *`, `0 11`, `0 17` → **8 ejecuciones al día**. (Desactivado manualmente el
2026-11-06 para el rediseño: `gh workflow enable reading-catalogue-sync.yml` lo reactiva.)

Medido en el run `42168267742` (2026-11-06, 1 029 ISBN examinados, 181 aceptados):

| # | Paso | Duración | Qué hace | Problema |
|---|---|---|---|---|
| 1 | Setup + `pip`/`npm ci` | ~3 min | | |
| 2 | "Test the ingestion contracts before network access" | **13 min** | `unittest discover test_reading*.py` (410 tests) | Prueba el **código**, que ya probó el Required merge gate al entrar en main. Duplicado. |
| 3 | `ingest` | **39 min** | Recorre índices de 8 fuentes, descarga fichas (1,5 s entre peticiones), portadas, valida | Serie, una petición cada 1,5 s; lee fichas **antes** de ordenar por fecha y cupo (gasta red en libros que no entran); por cada aceptado copia y valida el catálogo entero (`reading_intake_pipeline.py:452-485,577-580,645-708`). Los aceptados viven en el árbol de trabajo hasta la PR |
| 4 | `market_refresh` – valoraciones | 8 min | Goodreads (100/día), Google Books (40), Hardcover (40) | |
| 5 | `market_refresh` – precios Amazon | 9 min | Creators API, barrido de 7 días | Precios escritos en `data/reading-catalogue.json` y "publicados hasta que otro los reemplace" (ver 6.3) |
| 6 | `follow_main` | <1 min | Rebase del lote sobre main | Choca si otra PR tocó el JSON monolítico |
| 7 | `assemble` – build | 4 min | Catálogo (**dos veces**: `refresh-reading-catalogue.py:254,261`), RSS Pinterest, editoriales, page-order, shell, sitemap, Pagefind + todos `--check` | |
| 8 | `assemble` – tests | **21 min** | `tests/test-reading-catalogue.py` + **otra vez** los 410 tests | Duplicado del paso 2 y del Required merge gate. En este run **falló aquí y se perdieron los 181 libros** |
| 9 | PR + `publish_generated` | 70–140 min | `update-branch`, espera ~12 workflows, merge, espera Pages | Ver 4 |

Ruta feliz (#1192, 102 libros): **70 min de reloj solo en CI de la PR, 381 min de runner**; el reflow solo,
~284 job-min.

### 3.1 Workflows que espera el publicador

`publish-reading-refresh.py:run` espera, en la PR del lote: `required-merge-gate`, `public-artifact-contract`,
`sitewide-reflow-qa` (8 shards, 31–47 min cada uno), `pa11y-baseline`, `lighthouse-ci`, `visual-regression-qa`,
`content-index-check`, `broken-links`, `reading-intake-qa`, `recommendations-browser-qa`,
`reading-pinterest-rss-qa`. Además se disparan por `pull_request` otros workflows: **74 de los 87 workflows del
repo** tienen disparador `pull_request`.

Duraciones medianas (últimos 20 runs): Required merge gate 30 min (máx. 142); reflow 46 min (máx. 143);
Deploy Pages 4 min.

### 3.2 La "vía de contenido"

`scripts/ci_content_lane.py` decide si una PR es solo contenido y permite reducir la auditoría. Admite
`assets/page-order.generated.js` en los globs, pero `is_content` sigue rechazando JS/CSS ejecutable fuera de
Pagefind; más de 60 páginas cambiadas (`MAX_PAGES`) fuerza `full`. Detalle verificado en 3.12
(`scripts/ci_content_lane.py:38-72,81-84,115-129`).

### 3.3 Reintentos y bucles

- Una PR de lote fallida se queda abierta; la siguiente ejecución decide en `resume_pending`: `resumed` (esperar),
  `carry` (trasladar datos a main nuevo) o `regenerate` (cerrarla y **volver a consultar todo desde cero**).
- Si GitHub declara la PR `BEHIND` (avanzó main y la protección lo exige) → `update-branch` → **toda la CI de nuevo**
  (~75 min) (`publish-reading-refresh.py:94-101`). Por eso la regla "no fusionar nada durante la ingesta".
- El publicador espera hasta 2 min a que aparezca cada workflow, despacha el que falta, consulta cada 30 s y
  **reintenta una vez** cada workflow fallido (`publish-radar-refresh.py:139-211`).
- Encadenamiento: una carga que acepta libros dispara otra ejecución, además de los 8 cron
  (`reading-catalogue-sync.yml:117-130`); `carry` tiene un segundo intento propio (`:101-115`).
- 8 ejecuciones al día × ~2 h de CI = el lote de una ejecución todavía se está probando cuando arranca la siguiente.

### 3.4 Despliegue (`deploy-pages.yml`)

No recompila el catálogo: empaqueta el HTML **ya versionado** con `scripts/build-public-dist.py` (lista blanca) en
`.preview-dist`, lo valida, construye **también el artefacto del commit anterior** solo para derivar IndexNow
(`deploy-pages.yml:43-73`) y hace smoke test. 4 min de mediana.

### 3.5 Valoraciones y Goodreads

- 141 de 843 libros tienen valoración (134 Goodreads por ISBN, 7 Hardcover). Google Books: 40/día si hay clave.
- Los datos sí tienen el enlace: **los 843 libros** guardan `resenas: Buscar reseñas en Goodreads` (búsqueda por
  ISBN, `reading_intake_pipeline.py:229`). Pero el HTML lo filtra a propósito (`build-reading-catalogue.py:1103`)
  y la única vía visible era el JS de la caja de valoración, que mostraba «Goodreads · ver opiniones»
  (`/book/isbn/<ISBN>`).
- #1190 (commit `5c64209e72`, 2026-11-06) quitó ese enlace del JS ("Goodreads bloquea") **sin consultarlo con
  David**. Hoy ~700 fichas no tienen ni valoración ni enlace. **Restauración en curso** (rama
  `fix/restaurar-enlace-goodreads`).
- Google Books y Hardcover exigen coincidencia de ISBN, título y autor; las valoraciones caducan a 30 días y se
  renuevan desde 7 días antes (`reading_ratings_refresh.py:65-153,214-217`). Google/Hardcover solo con secreto.

### 3.6 Textos propios (GPT)

`scripts/reading-texts.py` genera la orientación de cada libro con **ChatGPT web por CDP en el equipo local**,
valida, guarda en `.local/reading-texts/out` y publica con su propia PR. No forma parte de la ingesta: los libros
se publican sin texto y el texto llega días después en otra PR que vuelve a regenerar páginas y disparar toda la CI.
419 de 843 libros tienen texto.

### 3.7 Amazon

- Creators API (elegible desde 22/10): solo el ASIN puede guardarse de forma persistente; precios y datos, 24 h;
  imágenes, nunca.
- El código puede sacar formatos y portadas reales de la **página** de Amazon (`discover_page_formats`,
  `discover_real_covers`, `refresh-reading-catalogue.py:198-214`), pero en la nube ambos cupos están a 0
  (`reading-intake-config.json:232-237`): hoy solo lo hace la auditoría local `reading-amazon-audit.py`, con su PR.

### 3.8 De dónde sale cada dato y qué decide si un libro entra

| Dato | Origen | Referencia |
|---|---|---|
| ISBN | URL (Penguin), ficha (Planeta, genéricas), TodosTusLibros/sitemap, radar Amazon (solo ISBN; la ficha se lee en TodosTusLibros) | `reading_intake_pipeline.py:413-417,488-490,531-553`; `refresh-reading-catalogue.py:95-114` |
| Título, autor, editorial, fecha, encuadernación, páginas | Parser de cada proveedor elegido en `read_edition`; título y autoría normalizados | `reading_intake_pipeline.py:202-218,398-403,640` |
| Sinopsis | Ficha editorial / CEGAL; la breve es obligatoria; la completa se completa después en libros antiguos | `:242-247,292-315,612-613` |
| Portada | Fichero oficial de la editorial (tamaño y proporción validados, WebP); para TodosTusLibros, **portada tipográfica propia** | `:251-264,657-668` |
| PVP | Ficha editorial → `pvp_centimos` | `:237-238` |
| Precios por formato | Creators API → `formatos_compra` | `refresh-reading-catalogue.py:217-227`; `reading_amazon_market.py:349-371` |
| Formatos | Encuadernación editorial; Kindle/audiolibro por API o búsqueda (página desactivada en CI) | `reading_amazon_market.py:449-470` |
| Valoración | Goodreads público (siempre), Google Books y Hardcover (con secreto) | `refresh-reading-catalogue.py:171-190` |
| Autor | Ficha derivada de sus libros + enriquecimiento editorial + hasta 10 consultas de Wikipedia | `reading_intake_pipeline.py:267-289,730-736` |
| Editorial | Directorio y alias; si no está, registro propio del catálogo con fuente | `:617-630` |
| Categorías | `materias` → mapa de géneros → temáticas nuevas + edad + derivadas; en refrescos se conservan las web anteriores y exclusiones manuales | `:143-199,644-646,683-706` |

**Entra** si tiene: fuente revisada, ISBN válido, sinopsis breve, editorial resoluble, fecha dentro de la ventana
(solo si es de precisión diaria), autoría sin conflicto, portada válida, clasificación posible y datos para al menos
dos módulos de orientación (incluido `para_quien`); y el catálogo completo sigue validando (`:595-707`).

**No entra**: autoedición conocida, idioma/ISBN/encuadernación inválidos, sin sinopsis, otra edición de una obra ya
publicada, pack/estuche, conflicto o cambio de autor o cubierta en un refresco, fuera de ventana o datos
insuficientes. Casi siempre queda pendiente con reintento; los motivos duraderos esperan 180 días
(`:431-438,610-652,700-728`).

`max_new_books` (200) limita solo las **altas**; las actualizaciones no cuentan (`:579,711,738-739`).

### 3.9 Textos GPT: selección, vigencia, petición, validación y publicación

| Fase | Comportamiento comprobado | Fuente |
|---|---|---|
| Selección | Solo libros publicados con módulos posibles. Prioriza los comprables, después los que admiten más módulos y finalmente la fecha más reciente. | `scripts/reading-texts.py:216-237` |
| Vigencia | El hash incluye evidencias estables, módulos y `VERSION = 3`; excluye precios y afines. Un texto solo queda fuera de la cola si coinciden `fuente_hash`, versión y validador, sin descartados. | `scripts/reading-texts.py:34,208-230` |
| Petición a GPT | GPT recibe únicamente evidencias de la edición, familia, módulos permitidos y, si procede, errores anteriores. Se le piden bloques orientados a necesidades concretas: público, edad/sensibilidad, edición, temas/uso, formato y lecturas afines. | `scripts/reading-texts.py:73-94,136-156,240-250` |
| Corrección | En un mismo chat admite hasta 3 turnos de reparación y uno de mejora para bloques válidos pero escuetos. | `scripts/reading-texts.py:39-40,536-595` |
| Validación | Exige módulo permitido, 80–650 caracteres, hasta 4 frases y evidencias existentes; rechaza copia de 8 palabras, cifras/nombres/afirmaciones no respaldados, opiniones, muletillas y metadiscurso. Exige al menos 2 bloques y 2 evidencias, una no bibliográfica. | `scripts/reading-texts.py:273-314,334-365` |
| Guardado | Conserva bloques válidos anteriores del mismo hash, suma reparaciones mejores y guarda versión, hash, descartados y origen `chatgpt-web`; hasta 4 intentos por hash. | `scripts/reading-texts.py:34-35,389-413` |
| Publicación | Espera si hay una carga reciente en CI; copia solo textos aún válidos a un worktree limpio de `origin/main`, regenera catálogo/shell/sitemap/Pagefind, ejecuta checks y tests, abre PR y usa el mismo publicador protegido. | `scripts/reading-texts.py:631-711` |

### 3.10 Qué genera `render_outputs`

Todos los renders parten del catálogo validado, la plantilla y el índice `libro_id → categoria_id`; además carga
textos propios, autores y editoriales (`scripts/build-reading-catalogue.py:1352-1363`).

| Salida | Render y datos consumidos | Fuente |
|---|---|---|
| Hub `recomendaciones/index.html` | `render_hub`: catálogo, libros publicados, categorías, precios/ofertas y plantilla. | `scripts/build-reading-catalogue.py:1012-1090,1364` |
| `recomendaciones/pagina/N/index.html` | El mismo `render_hub`, con número de página y lotes de `CATALOGUE_PAGE_SIZE`. | `scripts/build-reading-catalogue.py:999-1010,1365-1366` |
| Ficha `recomendaciones/libros/*` | `render_book`: libro, catálogo/categorías, texto propio, valoración aprobada, formatos/precios, autores, editorial y relacionados. | `scripts/build-reading-catalogue.py:360-457,577-792,1091-1168,1370-1371` |
| Página de autor | `render_author`: registro del autor, catálogo, sus libros y lista de autores activos. | `scripts/build-reading-catalogue.py:1194-1240,1372-1374` |
| Página de editorial | `render_publisher`: registro editorial, catálogo, sus libros, nombres y registros de autores activos. | `scripts/build-reading-catalogue.py:1257-1285,1376-1379` |
| Índice de autores | `render_authors_index`: autores activos y libros. | `scripts/build-reading-catalogue.py:1291-1305,1375` |
| Índice de editoriales | `render_publishers_index`: todas las editoriales del catálogo y libros; las fichas individuales solo se crean para editoriales activas. | `scripts/build-reading-catalogue.py:1306-1327,1376-1380` |
| Otros índices | Mapa del sitio, calendario ICS, ofertas JSON, `llms.txt` y entradas de lectura del registro de contenidos. | `scripts/build-reading-catalogue.py:838-889,1328-1396` |

### 3.11 QA que espera el publicador

El conjunto exacto son 11 workflows: diez del publicador común menos dos ajenos, más tres específicos de lectura
(`scripts/publish-radar-refresh.py:38-43`; `scripts/publish-reading-refresh.py:82,91-103`).

| Workflow | Alcance | Qué demuestra |
|---|---|---|
| `required-merge-gate.yml` | Contratos Python universales, gobernanza y presupuestos. | Que el repositorio satisface sus contratos generales; no demuestra por sí solo la navegación del catálogo (`.github/workflows/required-merge-gate.yml:60-86`). |
| `public-artifact-contract.yml` | Construye e inspecciona `.preview-dist`. | Que la lista blanca produce un artefacto público válido y sin contenido excluido (`.github/workflows/public-artifact-contract.yml:36-49`). |
| `sitewide-reflow-qa.yml` | Ocho shards; en vía de contenido, índices y páginas cambiadas. | Que la muestra no rompe reflow, tamaños objetivo, texto ni foco; no equivale a auditar todo el sitio en esa PR (`.github/workflows/sitewide-reflow-qa.yml:35,55-77,128-173`). |
| `pa11y-baseline.yml` | Cuatro shards del sitemap; muestra completa en vía de contenido. | Que las URL examinadas no superan la línea base de accesibilidad; no cubre URL no muestreadas (`.github/workflows/pa11y-baseline.yml:29-31,63-123`). |
| `lighthouse-ci.yml` | Rutas Lighthouse; reduce alcance en vía de contenido. | Que las rutas medidas cumplen sus assertions de rendimiento, accesibilidad, buenas prácticas y SEO configuradas (`.github/workflows/lighthouse-ci.yml:73-112`). |
| `visual-regression-qa.yml` | Capturas Playwright contra baselines comprometidas. | Que las superficies capturadas no difieren por encima del umbral; no valida semántica de datos (`.github/workflows/visual-regression-qa.yml:36-105`). |
| `content-index-check.yml` | Feeds, sitemap, calendarios, orden, navegación, breadcrumbs y otros índices. | Que los derivados e índices versionados corresponden a sus fuentes y contratos (`.github/workflows/content-index-check.yml:28-47`). |
| `broken-links.yml` | HTML cambiado en PR; sitio completo en ejecución programada/manual. | Que Lychee y el reintento independiente no encuentran enlaces externos rotos en ese alcance (`.github/workflows/broken-links.yml:58-112`). |
| `reading-intake-qa.yml` | Tests offline `test_reading*` y radar, sin red ni secretos. | Que parsers, ingesta y contratos de lectura pasan sus fixtures; no prueba proveedores vivos (`.github/workflows/reading-intake-qa.yml:53-60`). |
| `recommendations-browser-qa.yml` | Navegador del catálogo, builder `--check` y paginación. | Que interacciones visibles seleccionadas y artefactos del catálogo funcionan con los datos generados (`.github/workflows/recommendations-browser-qa.yml:71-97`). |
| `reading-pinterest-rss-qa.yml` | Compilación, tests, preview y generación efímera del RSS. | Que el feed se genera y valida offline; no publica ni prueba Pinterest real (`.github/workflows/reading-pinterest-rss-qa.yml:37-59`). |

### 3.12 Vía de contenido y auditoría nocturna

- La decisión usa el script y la política de la rama base: calcula el diff de tres puntos de la PR; si no puede,
  falla de forma cerrada a `full` (`scripts/ci_content_lane.py:12-18,107-129`).
- Solo admite rutas aceptadas por `allowed_path`; los globs abarcan datos, portadas/audio, HTML del catálogo,
  editoriales, sitemaps y Pagefind. JS/CSS ejecutable fuerza `full`, salvo JS generado dentro de Pagefind
  (`scripts/ci_content_lane.py:41-72,81-84`).
- La muestra es siempre los tres índices y todas las páginas HTML cambiadas que siguen existiendo, ordenadas por
  tamaño. Más de `MAX_PAGES = 60` páginas no-hub fuerza `full` (`scripts/ci_content_lane.py:36-38,87-104,126-129`).
- La vía reducida se aplica al menos en reflow, Pa11y y Lighthouse; los dos primeros auditan la muestra y los demás
  shards pueden pasar sin repetirla (`.github/workflows/sitewide-reflow-qa.yml:63-77`;
  `.github/workflows/pa11y-baseline.yml:63-89`; `.github/workflows/lighthouse-ci.yml:73-112`). Los workflows con
  exclusiones equivalentes se recuperan mediante la auditoría nocturna: `analytics-taxonomy-qa`,
  `cross-engine-smoke`, `csp-public-shell-qa`, `navigation-roundtrip-audit`, `public-time-semantics-qa`,
  `runtime-scoping-qa`, `sitewide-console-errors-qa`, `small-ui-audit`, `lighthouse-ci` y `pa11y-baseline`
  (`.github/workflows/weekly-full-audit.yml:29-39`).
- `weekly-full-audit.yml` está mal nombrado: su cron es **diario**, `23 2 * * *`; lanza diez workflows completos
  sobre `main`, espera su resultado hasta 170 min y falla si alguno no termina con éxito. Reflow queda fuera porque
  tiene cron nocturno propio (`.github/workflows/weekly-full-audit.yml:1-11,29-39,41-68`).

### 3.13 Los 16 workflows con cron

Horas en **UTC**, tal como están escritas en cron. «Escribe en main» significa que el workflow puede producir un
cambio que acaba en `main`; abrir una PR protegida cuenta como «sí, vía PR». Las duraciones no extraíbles del código
se marcan **[sin medir]**.

| Workflow | Cron (UTC) | Duración típica | ¿Escribe en `main`? |
|---|---|---:|---|
| `atlas-directory-sync.yml` | lunes 00:00 | **[sin medir]** | Sí, vía publicador/PR (`.github/workflows/atlas-directory-sync.yml:52-66`) |
| `broken-links.yml` | lunes 02:00 | **[sin medir]** | No (`.github/workflows/broken-links.yml:25-26,43-116`) |
| `live-production-pwa-qa.yml` | diario 03:11 | **[sin medir]** | No (`.github/workflows/live-production-pwa-qa.yml:7-8,51-52`) |
| `navigation-roundtrip-audit.yml` | viernes 04:23 | **[sin medir]** | No (`.github/workflows/navigation-roundtrip-audit.yml:54-55,94-106`) |
| `production-smoke-monitor.yml` | cada 6 h, minuto 17 | **[sin medir]** | No (`.github/workflows/production-smoke-monitor.yml:9-10,39-46`) |
| `reading-failure-resilience.yml` | miércoles 04:41 | **[sin medir]** | No (`.github/workflows/reading-failure-resilience.yml:22-23,62-83`) |
| `radar-source-monitor.yml` | lunes y jueves 00:00 | **[sin medir]** | No; actualiza artefacto/issue, no el árbol Git (`.github/workflows/radar-source-monitor.yml:8-9,39-67`) |
| `public-time-semantics-qa.yml` | miércoles 05:23 | **[sin medir]** | No (`.github/workflows/public-time-semantics-qa.yml:46-47,73-74`) |
| `radar-clock-refresh.yml` | diario 22:20, 23:20, 01:50 y 04:20 | **[sin medir]** | Sí, vía PR (`.github/workflows/radar-clock-refresh.yml:4-13,146-187`) |
| `reading-catalogue-sync.yml` | diario 00:00–05:00 cada hora, 11:00 y 17:00 | 63 min mediana; máx. 134 | Sí, vía PR (`.github/workflows/reading-catalogue-sync.yml:4-11,85-132`) |
| `reading-telegram-publish.yml` | cada hora, minutos 07, 22, 37 y 52 | **[sin medir]** | No; publica fuera de Git (`.github/workflows/reading-telegram-publish.yml:4-5,62-79`) |
| `weekly-full-audit.yml` | diario 02:23 | **[sin medir]** | No; despacha QA y espera (`.github/workflows/weekly-full-audit.yml:10-11,41-68`) |
| `postdeploy-deep-audit.yml` | diario 03:41 | **[sin medir]** | No (`.github/workflows/postdeploy-deep-audit.yml:102-103,120-229`) |
| `sitewide-reflow-qa.yml` | diario 03:17 | 46 min mediana; máx. 143 | No (`.github/workflows/sitewide-reflow-qa.yml:21-23,35`) |
| `staging-smoke-test.yml` | diario 01:25 | **[sin medir]** | No (`.github/workflows/staging-smoke-test.yml:5-6,26-29`) |
| `small-ui-audit.yml` | lunes 04:17 | **[sin medir]** | No (`.github/workflows/small-ui-audit.yml:41-42,69-83`) |

---

## 4. Fallos reales: últimas 20 ejecuciones de la ingesta

7 éxito, 12 fallo, 1 cancelada. **Todos los fallos ocurren en el paso único "Discover, validate and publish"**,
así que el log no dice qué etapa falló sin leerlo entero.

| Run | Causa | Categoría |
|---|---|---|
| 42168267742 | `unittest test_reading*` en `assemble` | Test de código dentro de la ingesta |
| 41964530313 | ídem | ídem |
| 41925708737 | ídem | ídem |
| 42159158439 | "PR contains a path outside the generated-artifact policy" | Política de rutas |
| 41981533719 | "Cambios fuera de los artefactos permitidos: recomendaciones/pagina/N/…" | Política de rutas (HTML nuevo no previsto) |
| 41974714609 | `git diff --check` (espacios en blanco en generado) | Higiene de generado |
| 42139480985 | `content-index-check.yml` falló | CI de la PR |
| 42042465084 | `sitewide-reflow-qa.yml` falló | CI de la PR |
| 42005453718 | `lighthouse-ci.yml`: job requerido ausente/saltado | CI de la PR |
| 41997393875 | `reading-intake-qa.yml` falló | CI de la PR |
| 41886786499 | `required-merge-gate.yml` falló | CI de la PR |
| 41906759739 | Pages falló tras el merge | Despliegue |

Lectura: **0 de 12 fallos son por datos malos de un libro**. Son el sistema probándose a sí mismo (tests de código,
política de rutas para HTML, CI de navegador sobre HTML generado). La cuarentena por libro ya existe pero no
cubre nada de esto.

---

## 5. Cosas innecesarias o duplicadas

1. Los 410 tests de código se ejecutan **3 veces** por carga (paso 2, paso 8 y Required merge gate de la PR).
2. HTML y Pagefind derivados se versionan: inflan cada PR a miles de ficheros y activan la CI de navegador.
3. La CI de navegador (reflow, pa11y, lighthouse, visual) prueba principalmente **invariantes de presentación**;
   algunas dependen de los datos y del HTML generado (desbordes, accesibilidad, enlaces o contenido visible). Una
   carga no cambia las plantillas, pero sí puede cambiar esas entradas y paga la batería entera.
4. Un JSON monolítico para 843 libros: todo choca con todo; `follow_main`/`carry`/`replay` existen solo por eso.
5. 8 ejecuciones diarias que se solapan con la CI de la anterior.
6. Textos GPT y auditoría de Amazon van en PR aparte y vuelven a regenerar y probar todo.
7. Las fichas se leen antes de ordenar por fecha y cupo: red gastada en libros que no entran.
8. Por cada libro aceptado se copia y valida el catálogo entero, y se copian todas las portadas y audios a un
   temporal (`reading_intake_pipeline.py:573-576,645-708`).
9. `build-reading-catalogue.py` corre dos veces antes de los `--check`.
10. Cada ejecución mezcla buscar novedades con mantenimiento (refrescos, pendientes, sinopsis, autores).
11. El despliegue construye dos artefactos (actual y anterior) solo para IndexNow.
12. La versión de cada JS/CSS (`?v=N`) va escrita en **todas** las páginas y `scripts/check-asset-versions.py` exige
    subirla con cualquier cambio: tocar una línea de `reading-catalogue.js` reescribe ~1 786 HTML y dispara la CI
    completa (comprobado al restaurar el enlace de Goodreads).
13. Test lento por diseño: `test_reading_related_books` tardaba 255 s porque pintaba sin el índice de categorías
   (arreglado en local: 16 s).

## 6. Riesgos y reglas

1. Las reglas de Creators API (solo el ASIN es permanente; precios 24 h; imágenes nunca) chocan con guardar precios
   en `data/reading-catalogue.json` "hasta que otro los reemplace". **Hay que confirmar el cumplimiento.**
2. Portadas: parte vienen de la página de Amazon (`discover_real_covers`). Hay que confirmar qué permite el
   programa de afiliados.
3. Sin trazabilidad por libro: no hay un registro "este ISBN se vio, se descartó por X, se publicó en Y".
   `reading-intake-state.json` y la cuarentena cubren solo una parte.

## 7. Decisiones de producto pendientes (David)

1. Goodreads: volver al enlace de búsqueda o mostrar valoraciones de otras fuentes (Google Books, Hardcover, Open
   Library, LibraryThing; Amazon, solo si su licencia lo permite).
2. Cuántos días hacia delante cubrir (hoy `preorder_days` 180) y cuántos hacia atrás (`lookback_days` 365).
3. "Todas las novedades": ¿todas las editoriales españolas o solo las fuentes y sellos cubiertos hoy?
4. ¿Se publica una obra o una edición? Hoy otra edición de la misma obra se excluye.
5. ¿Qué fuente manda por campo cuando discrepan editorial, CEGAL y Amazon?
6. Libros con fecha solo mensual: la ventana hoy solo se aplica a fechas diarias.
7. Ofertas o valoraciones caducadas que el proveedor deja de devolver: ¿borrar o mantener?

## 8. Preguntas para el rediseño (a responder una a una)

1. ¿Cómo se generan el HTML y Pagefind en el despliegue sin romper los workflows que hoy esperan HTML versionado?
2. ¿Qué almacén de trabajo usar para el estado por libro: una rama `datos` sin CI, otro repositorio, SQLite como
   artefacto o un fichero por libro en `data/`?
3. ¿Qué validación mínima garantiza una ficha correcta (esquema + reglas) en segundos?
4. ¿Qué parte de la CI de navegador debe correr en una carga (muestra post-despliegue) y cuál solo de noche o con
   cambios de plantilla?
5. ¿Cómo se integra la generación de textos GPT en la cadena (por API, no por CDP) sin bloquear la publicación?
6. ¿Por qué exigir datos para dos módulos GPT si el texto GPT no forma parte de la publicación inicial?
7. ¿Qué estados son definitivos y cuáles reintentables, y cuándo se deja de reintentar un candidato?
8. ¿Cómo se registra cada descarte y cada transformación de fuente a campo publicado (trazabilidad por ISBN)?
9. ¿Qué cobertura real aporta cada fuente y qué novedades quedan fuera?
10. ¿Qué repositorios abiertos resuelven esto (sitio estático generado desde datos, catálogos de libros, ingestas por
   etapas) y qué código se puede reutilizar?
