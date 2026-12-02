# Informe 02/12/2026: peso del sitio, Workers, CI y rondas GPT

## Problema → solución (sin parches)

| Problema | Causa medida | Solución estructural | PR |
|---|---|---|---|
| La carga se para con 0 altas (881 MiB > freno 850) | El peso es **HTML generado**, no imágenes. Las portadas y fotos de autor ya están en los repos de portadas (`data/reading-covers-store.json`: base `web-escritor-portadas` + almacenes adicionales, append-only, 33.024 nombres) | Workers Static Assets como hosting principal: sin el freno de 1 GB de Pages. Definitiva: sacar el HTML de git (r04) | #1709; después, PR de corte (`config/workers-reparto.json` host principal, noindex false, bloqueante) |
| QA de navegador intermitente (404, EncodingError) | `qa_static_server.py` bajaba miles de portadas en paralelo de GitHub Pages → 429 que se veían como 404 | Reintento con Retry-After (y 5xx), plazo, candado por nombre, escritura atómica, caché entre runs (`.github/actions/portadas-qa`) y contrato que exige la caché en todo job que arranca el servidor | #1713 |
| CodeQL cache-poisoning en workflow_run | Workflows `workflow_run` sin filtro de rama | `branches: [main]` + contrato `tests/test-workflow-run-solo-main.py`. Alertas 584–587 descartadas: falso positivo (CodeQL no modela el filtro) | #1710 |
| Cross-engine/Post-deploy caían por apt lento | Clave de caché con `env.ImageOS` vacío | Acción `navegadores` con caché de .deb y clave por imagen real | #1710 |
| Cola de Actions saturada | tool-tests.yml repetía en serie toda la batería de la puerta (2-3 h por PR) | Eliminado + guardia que impide que otro workflow de PR repita la batería | #1711 |
| Metas duplicadas (SEO) | Ediciones con la misma sinopsis | Meta propia única con ISBN, memo por firma | #1712 |

## Cuellos de CI medidos (pendiente de arreglar)

- Reflow: los shards 0, 2 y 3 tardan unos 29 min y el resto unos 10. Hay que reequilibrar por coste medido, no por número.
- offline-tests (shard 0): 23 min. content-indexes: 21 min.

## Rondas GPT

10 rondas en `docs/arquitectura-catalogo/gpt-2026-12-02-r01..r10-*.md`. La síntesis, con el estado de cada P0, está en
`docs/arquitectura-catalogo/gpt-2026-12-02-sintesis.md`.

## Pendiente (en orden)

1. Fusionar en serie, con `carga_en_curso.py` rc 0 antes de cada fusión y comentarios de CodeRabbit/Codex leídos:
   #1711 → #1710 (luego update-branch de #1702) → #1712 → #1713 → #1707 → #1709.
2. PR de corte a Workers; liberar host; humo y cabeceras; Search Console.
3. #1706: relanzar textos (carga motivo=manual) tras #1712 y #1713.
4. Reequilibrar los shards de Reflow y de offline-tests.
5. P0 de GPT con login de David: Search Console API, Bing Webmaster, Healthchecks.io.
6. Cola: #1698, #1679, #1680, #1636.

## Comprobado y no comprobado

- Comprobado: los tests locales de #1713 (10 OK), el contrato de #1711 y la medición de los tiempos de CI.
- Sin comprobar todavía: la CI completa de #1707 y de #1709–#1713, que sigue en curso. Una PR lanzada no es una PR aprobada.
