# Rondas GPT del 02/12/2026: síntesis y plan (problema = solución)

Diez rondas con ChatGPT (High, con búsqueda web). En cada una se pidieron 3 soluciones por problema, con repos y
documentación actuales, coste y riesgo. Las respuestas completas están junto a este fichero (`gpt-2026-12-02-rNN-*.md`).
Lo que sigue es lo que se adopta. Cada problema lleva su solución estructural y su estado; no hay parches.

| Ronda | Tema | P0 que se adopta | Estado |
|---|---|---|---|
| r01 | Hosting gratis sin el límite de 20.000 ficheros | Workers Static Assets como hosting principal (sin tope de tamaño total; 100.000 ficheros por versión en el plan gratuito) | PR #1709 (modo Workers-principal: `presupuesto_sitio` sin freno). Después, PR de corte (`config/workers-reparto.json` con host principal, noindex false) |
| r02 | ETL nocturno sin PR | Datos aparte del código, publicación desde artefacto, checkpoints reutilizables | En curso: catálogo troceado (#1702) y caché de generados (`.github/actions/materializar`) |
| r03 | CI de PR < 15 min | Medir la ruta crítica; consolidar jobs; CI selectiva por cambios; caché de dependencias; manifiesto de páginas afectadas | Medido (ver informe `.ci/`). #1711 quita tool-tests (70 min, duplicaba la puerta). #1715: Reflow con presupuesto fijo de fichas por run y cursor (K=7 fijo daba 60-70 min por shard en main y crecía con el catálogo; estimado ~22 min constante). Pendiente: offline-tests (0) 23 min y content-indexes 21 min |
| r04 | HTML fuera de git | Git guarda ingredientes (JSON, scripts, plantillas); HTML/sitemap/Pagefind se construyen en el build con caché por hash y contratos de paridad | Fase 5 de `02-rediseno.md`; `materializar_generados.py --asegurar` ya construye si falta |
| r05 | Pruebas de fallos (inyección) | Inyección HTTP en contratos (429/5xx/timeout); recuperación atómica; disco y límites | #1713: el servidor de QA trataba los 429 de Pages como 404; ahora reintenta con Retry-After y guarda la caché entre runs, con contrato por job |
| r06 | SEO del catálogo | Línea base en Search Console; hubs editoriales; control de URLs indexables; enlazado interno; canonical, sitemap y lastmod unificados | #1712: meta description única por ficha (ediciones con el mismo texto → ISBN). Hubs y enlazado: siguiente bloque |
| r07 | Indexación rápida | IndexNow incremental; Search Console API (sitemaps e inspección); sitemaps por mes con índice; lastmod real; noindex del espejo | IndexNow ya se envía en el deploy (`before_sha`); el espejo piloto es noindex. Pendiente: sitemaps mensuales y API de Search Console (necesita que David inicie sesión una vez) |
| r08 | Visibilidad en IAs (GEO) | Acceso de rastreadores de IA en robots; Bing AI Performance; informe generativo de Search Console; URLs canónicas | Hecho: robots.txt ya permite OAI-SearchBot, ChatGPT-User, GPTBot, PerplexityBot, ClaudeBot, Claude-SearchBot y Google-Extended, y enlaza llms.txt. Pendiente: alta en Bing Webmaster (login de David) |
| r09 | Valor único por ficha sin scaled content | Recomendador semántico propio (parecidos y alternativas), datos propios (fechas, premios, Wikidata) | Pendiente; requiere embeddings locales gratis (sin API de pago) |
| r10 | Observabilidad | Healthchecks.io (carga que no arranca); informe JSON + ntfy; reintento selectivo (tenacity); clasificador de errores; cuarentena por registro; verificación de producción | Ya existen la cuarentena por libro (`assemble`) y la verificación de producción (postdeploy). Pendiente: Healthchecks.io (login de David) e informe diario por ntfy |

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

## Sitemap: límite de 50.000 URLs (problema conocido, solución planificada)

`sitemap.xml` es un único urlset con 18.656 URLs (3 MB). El protocolo admite 50.000 URLs o 50 MB por fichero, y el
catálogo crece cada noche. Hay 75 scripts y tests que leen `sitemap.xml` directamente, así que la solución va en dos PR:

1. **Lector único** (sin cambio de salida): `scripts/sitemap_urls.py` y `qa/sitemap-urls.mjs` leen el sitemap siguiendo
   el `sitemapindex` si existe. Los 75 consumidores pasan a usarlos, y un contrato AST/regex prohíbe parsear
   `sitemap.xml` fuera de ellos.
2. **División**: `build-sitemap.py` escribe `sitemap.xml` como índice, con `sitemap-paginas.xml` y
   `sitemap-libros-AAAA-MM.xml` (por mes de alta, como recomienda r07). Cada hijo queda muy por debajo del límite y
   el lastmod de cada uno sale del máximo de sus URLs.

## Lo que necesita a David (una vez, abriendo Edge)

- Search Console: API de sitemaps e inspección (cuenta de servicio o OAuth).
- Bing Webmaster Tools: alta y AI Performance.
- Healthchecks.io: cuenta gratuita para el latido de la carga.
