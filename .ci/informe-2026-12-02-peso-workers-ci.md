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
| Sitemap a punto de pasar los 50.000 URL / 50 MB | Un solo fichero que crece con el catálogo | Índice con hijos troceados de forma automática y lector único con contrato (ningún consumidor lee hijos a mano) | #1716 |
| QA parity/reflow cancelada por tiempo (parity 2/4 a los 15 min con 4.662 páginas) | Número de fragmentos fijo (4 y 8) frente a un catálogo que crece cada noche | Job `plan` con `scripts/reparto_fragmentos.py`: fragmentos = ceil(páginas × s/página ÷ (objetivo − arranque)); hoy 9 y 13. Contrato: ningún workflow fija `SHARD_TOTAL` | #1717 |
| Carga sin cambios terminaba en rojo o abría PR vacía | No distinguía «sin diferencias frente a main» | Termina limpia sin PR | #1707 (MERGED 02/12 09:59) |

## Cuellos de CI medidos (pendiente de arreglar)

- Reflow y parity: resuelto en #1717 (el número de fragmentos sale del tamaño del catálogo).
- offline-tests (shard 0): 23 min. content-indexes: 21 min.

## Rondas GPT

10 rondas en `docs/arquitectura-catalogo/gpt-2026-12-02-r01..r10-*.md`. La síntesis, con el estado de cada P0, está en
`docs/arquitectura-catalogo/gpt-2026-12-02-sintesis.md`.

## Pendiente (en orden)

1. Fusionar en serie, con `carga_en_curso.py` rc 0 antes de cada fusión y comentarios de CodeRabbit/Codex leídos:
   #1711 → #1710 (luego update-branch de #1702) → #1712 → #1713 → #1709 → #1714 → #1715 → #1716 → #1717
   (#1715 y #1716 tocan `qa/sitewide-reflow-browser.mjs`; #1717 puede chocar con ellas en `sitewide-reflow-qa.yml`).
2. PR de corte a Workers; liberar host; humo y cabeceras; Search Console.
3. #1706: relanzar textos (carga motivo=manual) tras #1712 y #1713.
4. Reequilibrar offline-tests y content-indexes con el mismo patrón de plan que #1717.
5. P0 de GPT con login de David. Pestañas abiertas en Edge 9263 (perfil de configuración web): Search Console, Bing Webmaster
   y alta de Healthchecks.io. Cuando David entre, Claude configura la API de Search Console (sitemaps + inspección),
   Bing (AI Performance) y el latido de la carga en Healthchecks.
6. Cola: #1698, #1679, #1680, #1636.

## Comprobado y no comprobado

- Comprobado: los tests locales de #1713 (10 OK), el contrato de #1711 y la medición de los tiempos de CI.
- Comprobado además: 7 tests de `test_reparto_fragmentos.py` y los de workflows (#1717), el lector de sitemap (#1716); #1707 fusionada.
- Sin comprobar todavía: la CI completa de #1709–#1717, que sigue en curso. Una PR lanzada no es una PR aprobada.
