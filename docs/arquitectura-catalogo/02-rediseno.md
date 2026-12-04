# Catálogo de lecturas — rediseño propuesto

Fecha: 2026-11-06. Parte de `01-estado-actual.md`, que GPT/Codex ha validado en 3 revisiones. Este documento es la síntesis de
5 consultas a GPT/Codex, con acceso de solo lectura al repositorio y búsqueda web, una por bloque. Las respuestas completas
se guardaron como anexo de trabajo. **Nada de esto está implementado ni medido**: las cifras de ahorro son proyecciones a
partir de lo medido hoy.

## 0. En una frase

Hoy cada carga es una PR que versiona ~1 800–3 400 ficheros generados y paga ~380 min de runner. Lo propuesto es **un
workflow nocturno con un único dueño de la publicación**:

1. descubrir por fecha y leer fichas (estado en la rama `reading-state`);
2. un documento por libro;
3. puertas de datos y build candidato **una sola vez**;
4. **despliegue del artefacto** construido desde la rama `reading-candidate` y, después del deploy verificado, promoción fast-forward de ese commit a `main` (Publicación A: novedades);
5. barrido de precios de todos los libros y, si algo cambió, segundo despliegue (Publicación B: mercado);
6. una revisión posterior con cuarentena.

Coste: se publican tres métricas separadas (minutos bloqueantes, minutos totales y hora de novedades en la web). La
estimación inicial, que hay que medir en la fase paralela, es de **45–80 runner-min bloqueantes y 55–95 totales por noche**, con un objetivo, tras optimizar, de 35–60 bloqueantes. 

| Misma noche, mismo volumen (~850 libros, novedades del día) | Hoy (medido) | Propuesto (estimado) |
|---|---|---|
| Ejecuciones de ingesta | 40 en 5 días (8/día, la mayoría fallidas o repetidas) | 1 (A + B) |
| Reloj hasta novedades en la web | ≥1,5–3 h por carga (39 min de ingesta + ~55 min de CI de la PR + cada repetición por `BEHIND`, ~75 min), derivado | ~1 h 15 min (00:17 → ~01:30), estimado |
| Runner-min bloqueantes/día | ingesta 375 (medido: 1 877 en 5 días, sumando jobs) + CI de la PR de carga 549 (medido en la última) × ~2,2 cargas fusionadas/día ≈ **1 580** | 45–80, estimado |
| Runner-min totales/día | ≥1 580 más las repeticiones y las auditorías diarias sueltas | 55–95 (más la auditoría profunda semanal), estimado |
| Deploys de Pages | 1 por push a `main` (varios al día) | 1–2 (A y, si cambia, B) |
| Artefactos | `github-pages` de ~84 MB, 1 día | el mismo artefacto; se archivan solo las 3 últimas releases completas (~250 MB) y las anteriores se borran por API, porque se reconstruyen desde su commit |
| Almacenamiento y transferencia | repositorio público: los minutos de runner y el almacén de artefactos no se facturan; el límite práctico es la cola de 20 jobs | igual, con la cola libre de día |

El ahorro real se calcula con las ejecuciones de la fase paralela, no con esta estimación.

Revisión 12: incorpora la revisión 10 de Codex (si `main` avanza, se reconstruye y valida el candidato sobre la nueva punta y se promociona exactamente el SHA servido).

Revisión 11: incorpora la revisión 9 de Codex (promoción con rebase si `main` avanzó; escritor único serializado en `reading-state`; consumidores secundarios con offset propio que no bloquean la cola).

Revisión 10: incorpora la revisión 8 de Codex (estados durables de publicación con recuperación desde el SHA servido; escrituras CAS sin conflictos en `reading-state`).

Revisión 9: incorpora la revisión 7 de Codex (consumidor único que reactiva la cola; coste en las mismas tres métricas, con runner-min medidos).

Revisión 8: incorpora la revisión 6 de Codex (estado único en `reading-state`, cola sin pérdidas, rollback de datos frente a rollback completo, coste con la misma base medida).

Revisión 7: incorpora las revisiones 4 y 5 de Codex:
- B se construye sobre la release A ya promovida;
- el rollback se trata como una release nueva y se promueve a `main`;
- el TTL de precios se aplica en A;
- un único workflow despliega, con cola durable;
- revisión tras A y tras B;
- rollback en la misma fase que el nuevo modelo de publicación;
- costes con base común.

Revisión 6: incorpora la 3.ª revisión de Codex (5 puntos):
- cinco jobs explícitos;
- cola de publicación con `release_id`;
- los datos candidatos se promueven a `main` solo después del deploy verificado;
- rollback ejecutable con releases archivadas;
- métricas de precios `attempted`, `resolved` y `freshness`.

Revisión 5: incorpora la 2.ª revisión de Codex (8 puntos):
- el artefacto de Pages pasa a ser la unidad atómica;
- un único dueño del deploy, sin cancelar publicaciones;
- reanudación real con `run_id` lógico y menos jobs;
- el estado vive en la rama `reading-state` en lugar de SQLite;
- dos publicaciones (novedades y mercado);
- contrato de cobertura de precios;
- coste coherente;
- contrato `content_modified_at`, `Offer` y `lastmod`.

Revisión 4: solo arquitectura (decisión de David: las políticas de terceros no condicionan el diseño; el aviso de afiliado está en la página legal). Añade transacción por bundle y manifiesto `current.json`, buzón GPT idempotente, GPT fuera de los jobs de Actions, precios de **todos** los libros a diario, portadas propias, feed de novedades y benchmark de valoraciones. Revisión 3: decisiones de David (GPT por chat, todas las fuentes, objetivo clics + SEO). Revisión 2: incorpora la revisión de GPT/Codex de este documento, con coste realista, varios jobs, alcance del commit,
puerta previa con build candidato, nueva fase de compatibilidad y riesgos de migración (sección 8).

## 1. Flujo objetivo (el de David) y cómo se cubre cada paso

| Paso | Hoy | Propuesta | Ahorro estimado |
|---|---|---|---|
| 1. Traer libros por rango de fechas sin repetir | 8 fuentes en serie, se leen fichas **antes** de ordenar y cortar por cupo, 1,5 s globales | **Descubrimiento barato** (sitemap, índice, feed, DILVE/ONIX si se consigue acceso) que solo guarda ISBN, URL, fecha y `lastmod`. Después, colas `hoy → mañana → próximos → relleno`, y se leen fichas solo hasta llenar el cupo. Ventana solapada de 48 h y deduplicación por ISBN. Límite de **1,5 s por dominio** (no global), con 6–8 dominios en paralelo, `ETag`/`If-Modified-Since` y respeto a 429/`Retry-After` | 20–30 de los 39 min de `ingest` |
| Estado sin repetir | JSON versionado más caché de Actions evictable; no hay traza por ISBN | **Estado por ISBN**: `descubierto/leído/enriquecido/validado/publicado/descartado_definitivo/reintentable`, con motivo, fuente, intentos, `next_attempt_at` y eventos. Vive en la rama `reading-state` (texto particionado, un commit por checkpoint cada 10–20 libros, avance fast-forward; ver 4.2). SQLite descartado | No se pierden lotes; hay traza de cada descarte |
| 2. Un documento por libro (Amazon + imagen + GPT) | Cuatro almacenes (catálogo, textos, mercado, portadas). GPT y Amazon van en PR aparte | `data/readings/<isbn13>.json` con los bloques `identity`, `edition` (portada descargada y guardada por nosotros en `assets/reading-covers/`, de la fuente que la tenga: editorial, Amazon u otra), `amazon` (ASIN y formatos), `orientation` (texto GPT con hash de evidencias) y `rating`. La valoración (proveedor, nota, votos, TTL de 30 días) vive en un fichero propio de mercado y valoraciones,
el sucesor de `assets/reading-market.json`, para que refrescarla no reescriba ~850 documentos. Los precios van en el fichero de mercado, **refrescados para todos los libros cada noche** (Publicación B) con Creators `GetItems` en lotes de 10 ASIN, contados sobre el **inventario real de ASIN por formato**, no por ISBN (hoy `reading-intake-config.json:234` reparte el catálogo en 7 días: pasa a 1). Para cada libro y formato el resultado es uno de cinco estados: `consultado`, `precio_actualizado`, `sin_precio`, `error_reintentable` o `sin_asin`. Hay tres métricas contractuales:
- `attempted` = 100 %;
- `resolved` (`precio_actualizado` o `sin_precio`, incluido "confirmado sin cambio"), con un umbral medido, inicialmente
  del 95 %;
- `freshness`, con un TTL máximo de 3 noches por oferta; pasado ese plazo, el precio y el `Offer` se retiran y queda el enlace con tag. El TTL se aplica ya en `mutar-a`: A nunca publica un precio vencido, y B solo añade precios renovados.

Si `resolved` no llega al umbral, se reintenta hasta las 04:00 y, si sigue sin llegar, B no se publica y queda la release
A. Un precio heredado nunca se marca como actualizado. Los enlaces con `tag` se validan para el 100 % del inventario en
cada build, al margen de los precios y el scraping de `reading-amazon-audit.py` solo como respaldo para los ASIN que la API no devuelva. Sustituye la auditoría libro a libro con 15 s de pausa desde el PC | Sin PR de textos ni de Amazon (~380 runner-min cada una) |
| Texto GPT | ChatGPT web por CDP, con hasta 4 intentos y PR aparte | **Se mantiene el chat por CDP en el PC (decisión de David: la API consume saldo y puede bloquear).** Cambia el acoplamiento: el worker local genera textos con caché por `SHA-256(prompt_version + evidencias)`, los valida (`reading-texts.py:273-365`) y los deja en un **buzón** (asset de Release `reading-texts-inbox`, un NDJSON por tanda con ID único y checksum; el nocturno registra los IDs ya incorporados, de modo que repetir una tanda no duplica nada y una tanda corrupta se descarta sin parar la noche). Nunca escribe en `main`. El job nocturno recoge el buzón y lo mete **en el mismo commit de datos**. Un libro sin texto se publica con `orientation.status=pending` y un **bloque propio determinista** (edición, formatos y precios, público, materias, otros libros del autor y la editorial), para que la ficha aporte algo desde el primer día; si el PC o el chat no están, la noche no se bloquea | Fuera la PR de textos; el chat deja de ser camino crítico |
| 3. Tests y restricciones | Tests 3 veces por carga (13 + 21 min) y 11 workflows con navegador completo | **Tres puertas**: (a) por libro, con JSON Schema y reglas, y un fallo va a cuarentena (presupuesto agregado medido, no por libro); (b) por lote, antes del commit, con unicidad, referencias, un **build candidato completo en un directorio temporal** (paridad catálogo↔índices↔sitemap, manifiesto de salidas, HTML estático de las páginas nuevas), los 75 contratos de `check-reading-data.py` y una muestra de navegador de 8–12 URL sobre ese candidato, **≤5–10 min**; (c) por código, con la batería completa solo si cambian scripts, plantillas o JS/CSS, más la auditoría profunda completa **solo si cambia el código y una vez por semana**; cada noche, contrato, smoke y muestra estratificada | ~360 runner-min y ~55 min de reloj por carga |
| 4. Una subida | PR, 11 workflows, `BEHIND`/`update-branch`, `carry` y reintentos | **El artefacto de Pages es la unidad atómica**: se construye una vez, se valida, se despliega ese mismo artefacto y se verifica el SHA servido. Dentro lleva `publish-manifest.json` (SHA, run_id e ISBN publicados), que Telegram, Pinterest e IndexNow leen del sitio servido, no de `main`. **Rollback ejecutable**: cada release aprobada se archiva además como artefacto genérico con SHA-256 y `retention-days: 30` (por defecto, `upload-pages-artifact` solo guarda 1 día). Hay dos rollbacks. **Rollback de datos** (el código servido es el mismo que el de `main`): es **una release nueva**, y el bot solo toca `data/**` y `assets/reading-covers/**`. **Rollback completo** (el fallo viene del código): lo lanza una persona o el workflow con permiso de código, revierte o promueve también el commit de código correspondiente, reconstruye desde ese par código+datos y valida la reconstrucción (contrato, smoke y digest) antes de reabrir la cola. En ambos casos el workflow `Rollback` es una release nueva: descarga la elegida, verifica el digest, la despliega, la revisa y promueve a `main` un commit de recuperación con los mismos datos antes de admitir otra publicación (si no, el siguiente deploy desde `main` desharía el rollback); se guardan las 3 últimas completas y las anteriores se reconstruyen desde su commit. **Los datos nunca llegan a `main` antes de estar servidos**: se construye desde un `source_sha` fijo en `reading-candidate`. Antes del deploy se comprueba que `base_sha`, `data_sha` y el digest coinciden con el manifiesto; si `main` avanzó, el candidato se invalida y se reconstruye. Tras el deploy verificado, ese commit pasa a `main`. Así un deploy de código, que construye desde `main`, nunca publica datos sin validar. La promoción a `main` por un bot, con ruleset limitado a una lista explícita de rutas: `data/**` (incluido `data/reading-pinterest-state.json`) y `assets/reading-covers/**`. El RSS de Pinterest pasa a generarse en el build. Si `main` avanzó, el candidato se reconstruye (no basta con repetir la puerta). Nunca toca código ni workflows | Desaparecen PR+BEHIND (~75 min por repetición) |
| Construir | HTML y Pagefind versionados en git, con `?v=N` en todas las páginas | El job `mutar` construye `_site/` **una sola vez** (es el build candidato de la puerta) y `publicar` despliega ese mismo artefacto; los deploys de código usan el mismo script. Orden: catálogo → editoriales/sitemap/shell → Pagefind → contrato → smoke → Pages. **Cache-busting por hash de contenido** (`reading-catalogue.<hash>.js`) en el artefacto. IndexNow (Bing y compatibles) se calcula por **impacto de datos** (`route-impact.json`) en vez de construir el sitio anterior; para Google, `sitemap` con `lastmod` real y un **feed Atom de novedades** enviado como sitemap en Search Console. Se conserva `build-reading-catalogue.py`: no compensa migrar a Eleventy/Astro/Hugo ahora | 1 787–3 432 ficheros por carga y la reescritura de 1 786 HTML por cada cambio de JS |
| 5. Revisión posterior | smoke de deploy, `postdeploy-deep-audit` y auditorías diarias sueltas | Revisión del SHA servido, el hub, las URL nuevas, la muestra estratificada, los conteos y la ausencia de datos Amazon caducados. Con **un único intento correctivo**: si el fallo se aísla a un ISBN, se restaura su versión anterior y se manda a cuarentena; si es global, se revierte el lote. Si IndexNow falla, solo alerta. Si hay un segundo fallo, se para y se abre una incidencia | No se revierten centenares de libros por uno |

## 2. Valoraciones y Goodreads (decidido)

- **Amazon Creators API no da nota** (`CustomerReviews` devuelve `null`). LibraryThing tampoco por ISBN.
- Nota mostrada, primera que exista: **Open Library** (obra) → **Hardcover** → **Google Books**. Se guarda proveedor,
  nota, votos y fecha en el fichero de mercado y valoraciones, con refresco escalonado de 30 días.
- Se muestra con fuente y número de votos ("4,1 · 230 valoraciones en Open Library"). Por debajo de 5 votos no se
  muestra nota.
- **Siempre, en todas las fichas**: "Ver opiniones en Amazon" (`/product-reviews/<ASIN>?tag=…`, enlace de afiliado, con
  ASIN) y "Goodreads · ver opiniones" (`/book/isbn/<ISBN>`), este en segundo plano para no restar clics a Amazon.
- **JSON-LD** `Book` con ISBN, autor, editorial y fecha. `Offer` (precio, moneda, URL y disponibilidad) se genera de
  la misma estructura que pinta el HTML (hoy no existe, `build-reading-catalogue.py:1122`), y un contrato compara HTML
  con JSON-LD.
- **`lastmod` veraz**: `content_modified_at` por ruta es el máximo de los cambios **visibles** (ficha, texto,
  disponibilidad o precio). No cambia si la consulta devuelve lo mismo. Hoy `build-sitemap.py:232-241` lo toma de
  `dateModified`, que es la fecha bibliográfica. `route-impact.json` alimenta a la vez el sitemap y IndexNow.
- **Cobertura medida antes de implementar**: benchmark con los 843 ISBN (cobertura, falsos positivos, votos y latencia
  por proveedor). Hoy hay 141 notas: 134 de Goodreads, 7 de Hardcover y 0 de Google. Open Library puntúa la obra, así
  que el orden es ISBN → edición → obra. Si la cobertura es baja, se añaden más fuentes.
- Restauración del enlace Goodreads: rama `fix/restaurar-enlace-goodreads`.

## 2b. Objetivo de negocio: clics en Amazon y SEO

Todo el sistema se evalúa contra esto (decisión de David):

- **Enlace de afiliado siempre válido**: `https://www.amazon.es/dp/<ASIN>?tag=<tag>`; sin ASIN, búsqueda por ISBN con
  tag. La puerta por libro rechaza cualquier enlace Amazon sin `tag` o con ASIN no verificado en los últimos 30 días.
  La revisión posterior comprueba una muestra de ASIN contra Creators (existe, disponible).
- **Datos de Amazon frescos**: precio y formatos de todos los libros se refrescan cada noche (Creators por lotes y
  scraping de respaldo); el enlace con tag está siempre.
- **CTR medible**: un tracking ID por tipo de botón (ficha, tarjeta, opiniones, formato) para saber qué convierte.
- **Novedad antes que nadie**: colas hoy → mañana → próximos; ficha publicada aunque falte el texto GPT.
- **SEO técnico**: `sitemap` con `lastmod` real por ficha, canonical, enlazado interno autor/editorial, IndexNow por
  impacto, página rápida (sin JS bloqueante). Se mide con Search Console y clics de afiliado.

## 3. Calendario nocturno propuesto

Hora de Madrid, fuera de las horas en punto:

| Hora | Paso |
|---|---|
| 00:17 | Descubrir (único cron; de día Actions queda libre) |
| ~00:25–01:05 | Leer fichas hasta llenar el cupo; ASIN y precio solo de los libros **nuevos**; recoger el buzón GPT |
| ~01:05–01:15 | Validar y build candidato (una vez) |
| ~01:15–01:30 | **Publicación A**: commit de datos, deploy del artefacto, verificación del SHA y avisos |
| ~01:30–02:00 | **Publicación B**: precios de todos los libros y valoraciones vencidas; build y deploy solo si cambió algo visible |
| tras cada publicación | `revisar-a` y `revisar-b`: smoke y muestra estratificada contra el SHA servido |

Los pasos se encadenan sin cron intermedios. Las novedades (Publicación A) deberían estar en la web hacia las **01:30**,
sin esperar a los precios. El barrido de mercado (Publicación B) corre después, con su propia hora límite (04:00) y
reintentos; si falla, las novedades ya están publicadas con los precios de la noche anterior. De día solo hay PR de código y `workflow_dispatch`. Los 16 cron
actuales se reordenan alrededor de esta ventana: la auditoría "weekly" (que en realidad es diaria), reflow y postdeploy
pasan a ir **después** de la carga, sobre producción.

## 4. Tensiones abiertas (a resolver antes de implementar)

1. **¿Dónde corre la noche?** **Todo en Actions**, en **un workflow** con **seis jobs** encadenados por `needs`:
   `mutar-a` (descubrir, leer, enriquecer los nuevos, aplicar el TTL de precios, validar y build candidato, en un solo
   runner), `publicar-a`, `revisar-a`, `mutar-b` (precios de todos y valoraciones vencidas), `publicar-b` y `revisar-b`.
   Cada revisión se hace contra el SHA servido, nada más publicar. Entre jobs solo viajan artefactos
   pequeños con su manifiesto, así que los jobs extra apenas suman runner-min. `mutar-b` parte **exclusivamente del SHA de A
   ya verificado y promovido a `main`**. Si A falla, B no corre esa noche. Las consultas de precios se pueden
   adelantar en paralelo a A, pero solo como caché de entrada.
   - **Reanudación real**: cada noche tiene un `run_id` lógico (`2026-11-06`), independiente de `github.run_id`. Cada
     etapa escribe un manifiesto con los hashes de entrada y salida en `reading-state`. `refresh --resume <run_id>`
     salta las etapas ya aprobadas. Un fallo se reintenta solo una vez por `workflow_dispatch` automático; el segundo
     fallo se avisa por Telegram.
   - **Un único workflow despliega**: `deploy-pages.yml`, que pasa a ser reutilizable (`workflow_call`) y es el único
     con permiso de Pages. El nocturno, los cambios de código y `rollback` lo llaman con un `release_id`. Hay dos
     capas de orden:
     - `concurrency: pages` con `cancel-in-progress: false` y `queue: max`, confirmado en la documentación de GitHub
       (hasta 100 pendientes, en orden FIFO). Sin él, GitHub solo deja una pendiente y sustituye las anteriores;
     - una **cola durable** `publish-queue/` en `reading-state`. Antes de desplegar se comprueba que el `release_id` es
       el siguiente válido; si no lo es, **queda pendiente** (no se pierde ninguna release válida). El **consumidor único** es un job de `deploy-pages.yml` que publica la cabeza de `publish-queue/`, sigue hasta vaciar la cola y, al terminar, se relanza con `workflow_dispatch` si queda algo; cada inserción en la cola también lo lanza, y un `schedule` cada 30 min que sale en segundos si la cola está vacía cubre un disparo perdido. Cada release tiene estados durables `pending → deploying → deployed → promoted → acknowledged` (un fichero por `release_id`), y cada paso es idempotente: tras una caída, el consumidor lee el `publish-manifest.json` servido; si el SHA servido ya es el de la release, salta el deploy y sigue con la promoción; si `main` ya contiene el commit, la marca como `promoted`. La release **sale de la cola en `promoted`**; los consumidores secundarios no bloquean deploys: Telegram, Pinterest e IndexNow tienen cada uno un **offset durable** (`consumers/<nombre>.json` con el último `release_id` procesado) y procesan en orden todas las releases posteriores con reintentos propios; si uno está caído, solo se retrasa él. **Si `main` avanzó entre deploy y promoción**: no se promociona nada distinto de lo servido. El commit de datos se rebasa sobre la nueva punta (sin conflicto: solo toca `data/**` y `assets/reading-covers/**`, reservadas al bot), y ese SHA nuevo es un **candidato nuevo**: pasa la puerta (b) completa con el código nuevo, se despliega y se promociona **exactamente el SHA servido**. Mientras tanto producción sigue sirviendo la release anterior, que ya era válida. El deploy de código que encoló el avance de `main` queda **sustituido** por ese candidato, que ya contiene ese código, para que un deploy de `main` sin los datos nunca los retire de producción. Si `main` vuelve a avanzar, se repite; tras 3 vueltas se para y avisa (de noche apenas hay merges de código). **Escrituras en `reading-state`**: todos los escritores (checkpoints del nocturno, inserciones y consumidor) usan compare-and-swap: `fetch`, aplicar el cambio sobre la punta, `push` sin `--force` y, si es rechazado, repetirlo hasta 5 veces con espera aleatoria. Además, todos los jobs que escriben en `reading-state` comparten `concurrency: reading-state` con `queue: max` y sin cancelación, así que en la práctica hay **un único escritor serializado** y el CAS es solo la red de seguridad. Si aun así se agotan los reintentos, el job falla sin haber confirmado su etapa: su manifiesto no existe en `reading-state`, y `refresh --resume <run_id>` o el `schedule` de rescate la repiten; ninguna mutación se da por hecha sin estar escrita. Cada escritor solo crea o modifica sus propios ficheros (checkpoint por `run_id`, una entrada de cola por `release_id`), así que los rebases nunca entran en conflicto y una inserción no se pierde nunca. Solo se descartan, con registro, las releases invalidadas explícitamente (`base_sha` superado o marcadas como anuladas). Un push de código no cancela una publicación que ya ha empezado.
     El nocturno despliega su artefacto explícitamente. El push de su commit de datos va marcado (`[datos]`) y
     `deploy-pages` lo ignora para no desplegar dos veces.
   - El PC queda para el worker GPT por chat, que solo deposita en el buzón (nunca escribe en `main`), y para la
     recuperación manual.
2. **¿Dónde vive el estado?** En la **rama `reading-state`**: texto particionado (cola, intentos, `next_attempt_at` y
   manifiestos de etapa, con NDJSON por ISBN o por prefijo), con un commit por checkpoint y avance fast-forward. Lo
   publicado se deriva de `data/readings/`, así que el estado solo guarda lo operativo. Así hay historial, rollback y
   recuperación con git normal, sin base binaria ni puntero mutable en Releases. SQLite queda descartado.
3. **Documento por libro**: decidido, `data/readings/<isbn>.json`. Diffs por ISBN, sin conflictos entre escritores;
   lo volátil (precio, nota) va aparte.
4. **Fuentes**: David autoriza todas las APIs que funcionen. DILVE requiere alta y no está operativo; se solicita.
   Mientras, la vía principal son los **sitemaps y feeds editoriales** (los más frescos), más todostuslibros y las
   fuentes actuales, con exhaustividad medida cada día.
5. **GPT por API**: descartado por David. Chat por CDP con buzón (ver tabla 1).

## 5. Decisiones de producto para David

Vienen de la sección 7 del 01:

1. Goodreads: **decidido**, siempre visible (sección 2).
2. Ventana: 180 días hacia delante y 365 hacia atrás, ¿se mantiene?
3. ¿"Todas las novedades" incluye todas las editoriales españolas (lo que exige DILVE) o solo las cubiertas?
4. ¿Se publica la obra o la edición?
5. ¿Qué fuente manda por campo cuando editorial, CEGAL y Amazon discrepan?
6. ¿Qué se hace con los libros que solo tienen fecha mensual?
7. Ofertas caducadas: decidido, TTL de 3 noches y luego solo el enlace (ajustable). Valoraciones: refresco a los 30 días; se mantienen hasta entonces.

## 6. Plan por fases y plazo

| Fase | Contenido | Días de trabajo |
|---|---|---|
| **0. Victorias rápidas** (sin cambiar de arquitectura) | Restaurar Goodreads (JS + tests). `reading-catalogue-sync.yml`: 1 cron nocturno + `workflow_dispatch`, fuera el test previo de 410 pruebas (`:85-86`) y el autoencadenamiento limitado al relleno manual (`:118-132`). `refresh-reading-catalogue.py`: fuera la 2.ª batería `test_reading*` (`:273-274`), sustituida por `check-reading-data.py`. `ci_content_lane.py`: que lo generado fuera de Pagefind no fuerce la vía completa (`:83-84`) y muestreo en lugar del límite de 60. QA requeridos: en PR solo de datos, contrato + datos + RSS + muestra; reflow, Pa11y, Lighthouse y visual quedan para código y noche. Los cambios de `wt-ingesta-rapida` se integran en PR revisadas, no se usan como dependencia | 2–3 |
| **0b. Compatibilidad** | Inventario de consumidores del HTML versionado (sección 8). Manifiesto de publicación con el SHA desplegado. Serializar todos los escritores de `main` | 2–3 |
| 1 | Documento por libro y esquema JSON | 2–3 |
| 2 | Descubrimiento separado de la lectura, colas por fecha, estado por ISBN y HTTP por dominio | 3–4 |
| 3 | Precios nocturnos de todos (Creators por lotes y contrato de cobertura), buzón GPT por chat y valoraciones | 3–5 |
| 4 | Puerta por libro y lote ≤5 min, con muestra de navegador | 2–3 |
| 5 | Nuevo modelo de publicación **completo antes del corte**: workflow nocturno de 6 jobs, `reading-candidate` y promoción, `deploy-pages` reutilizable con cola, archivo de releases y **rollback probado**, hash de assets, `content_modified_at`/sitemap/feed/IndexNow por impacto, generados fuera de git | 4–5 |
| 6 | Cuarentena automática por ISBN y alertas | 1–2 |
| 7 | Operación en paralelo 7 noches y retirada del monolito | 3 |
| Después | Autores, editoriales, atlas y concursos sobre el mismo contrato | 2–4 cada uno |

**Plazo:**

- Con la fase 0, que lleva **~3 días**, la carga diaria ya debería entrar de noche sin bloquear Actions de día.
- Con el rediseño completo, que lleva **20–28 días de trabajo + 7 noches de observación**, la web se actualiza cada noche
  con todas las novedades de las fuentes cubiertas, con 45–80 runner-min bloqueantes y 55–95 totales por noche (objetivo tras optimizar: 35–60 bloqueantes).
- Es una estimación, no una medición. El relleno del histórico, de ~1 000 candidatos pendientes, se termina en las
  primeras noches.

## 7. Repositorios y documentación para copiar o adaptar

| Qué | Para qué | Licencia | Uso |
|---|---|---|---|
| [actions/deploy-pages + upload-pages-artifact](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) | Build en deploy | — | Patrón ya presente en `deploy-pages.yml:92-109` |
| [CloudCannon/pagefind](https://github.com/CloudCannon/pagefind) | Pagefind sobre `_site/` | MIT | Patrón |
| [scrapy httpcache](https://docs.scrapy.org/en/master/topics/downloader-middleware.html) | Revalidación HTTP y caché | BSD-3 | Patrón |
| [scrapy-deltafetch](https://github.com/scrapy-plugins/scrapy-deltafetch) | Huella persistente por clave (ISBN) | revisar | Concepto |
| [Open Library import pipeline](https://docs.openlibrary.org/advanced/the-import-pipeline.html) | cola → parser → validador → import | AGPL | Solo arquitectura |
| [python-jsonschema](https://github.com/python-jsonschema/jsonschema) | Esquema por libro (Draft 2020-12, ya usado en el atlas) | MIT | Código |
| [githubocto/flat](https://github.com/githubocto/flat) | Commit solo con delta | MIT, archivado | Patrón o fork fijado |
| [simonw/git-scraper-template](https://github.com/simonw/git-scraper-template) | Scrape por cron y commit si cambia | sin licencia | Solo patrón |
| [Hardcover docs](https://github.com/hardcoverapp/hardcover-docs), [Open Library Books API](https://openlibrary.org/dev/docs/api/books), [Google Books](https://developers.google.com/books/docs/v1/using) | Valoraciones | — | API |
| [selectolax](https://github.com/rushter/selectolax) | Parseo HTML rápido | MIT | Código |
| [extruct](https://github.com/scrapinghub/extruct) | JSON-LD y microdatos de las fichas editoriales | BSD-3 | Código |
| [DILVE](https://web.dilve.es/asistencia-2/preguntas-frecuentes/) | Novedades nacionales incrementales (ONIX) | contrato | Por solicitar |

## 8. Riesgos de migración (revisión de GPT/Codex)

| Riesgo | Detalle | Mitigación |
|---|---|---|
| Preview en CI | Muchos workflows sirven el checkout con `python -m http.server 4173` (p. ej. `.github/workflows/a11y-regressions-browser-qa.yml:73-100`) | Construir y servir `_site/` antes de retirar los generados |
| Tests que comparan HTML versionado | `tests/test-reading-catalogue.py:58` exige igualdad con `recomendaciones/index.html` | Pasarlos a un directorio temporal o al artefacto |
| Service worker | Cachés versionadas y stale-while-revalidate (`service-worker.js:1-5,164-176`): el hash de JS no invalida HTML ni Pagefind antiguos | Contrato de actualización e invalidación, más prueba de navegación tras el deploy |
| Pinterest RSS | Lee el HTML renderizado (`scripts/build-reading-pinterest-rss.py:76`) y mantiene cola y estado (`:88,197-229`) | Generarlo tras el HTML candidato, persistir su estado y publicarlo de forma atómica con el sitio |
| Telegram | Lee el catálogo de `main` (`scripts/reading_telegram_worker.py:141`) 4 veces por hora: puede anunciar un libro antes de su despliegue | Consumir el SHA desplegado o un manifiesto de publicación |
| `radar-clock-refresh` | Otro escritor de `main` que regenera Pagefind y fusiona PR (`radar-clock-refresh.yml:35-56,98-139,166-185`) | Serializar escritores o sacarlo también del modelo de generados versionados |
| Deploy | Hoy solo empaqueta el checkout (`deploy-pages.yml:44-47`) | En la fase 5, verificar que `.preview-dist` contiene exactamente lo regenerado |
| Rollback | Revertir datos no deshace lo enviado a Telegram, Pinterest ni IndexNow | Idempotencia y registro del SHA publicado por cada consumidor |
| `GITHUB_TOKEN` | Un push con `GITHUB_TOKEN` no dispara otros workflows | Decidido: el nocturno es el dueño del deploy de sus datos y despliega su propio artefacto; `deploy-pages` ignora los commits `[datos]` y comparte `concurrency: pages` sin cancelar |
