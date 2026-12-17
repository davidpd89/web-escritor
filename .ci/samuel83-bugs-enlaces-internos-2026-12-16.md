# samuel83 · navegación interna de punta a punta (2026-12-16)

Contra la web publicada (solo lectura, robots respetado). Rastreo BFS `qa/enlaces_internos_recorrido.py` (3000 URLs desde `/`) y 60 fichas con Playwright `qa/enlaces_internos_fichas.py` (novedad, clásico, saga, sin portada, sin precio) cruzadas con `data/reading-catalogue`.

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| «Más del autor» lleva a «0 autores» (27 de 60 fichas; capturado) | Ficha de «Adversis» → «Más del autor» → `/recomendaciones/autores/#q=Jorge López Algarra` | `more_author_link` (scripts/build-reading-catalogue.py) enlaza a todo autor con una sola ficha, pero el índice de Autores solo lista autores con registro en `data/reading-authors.json` | El enlace solo se emite si el autor tiene registro (misma condición que `author_links`) | `tests/test-reading-more-author-link-needs-author-page.py`; lección `enlace-interno-sin-destino-poblado`; regresión de navegador en `qa/enlaces_internos_fichas.py` |

## Comprobado sin fallos (3000 URLs)
Enlaces rotos 4xx/5xx: 0. Cadenas de redirección o a sí mismas: 0. Anclas `#id` inexistentes: 0 (los `#edad=…`/`#estado=…` son estado del filtro, no ids; abren el catálogo filtrado). Migas (HTML y JSON-LD) rotas: 0. Texto de enlace a autor/editorial vs h1 destino: 0 (tras descartar saltos a la misma página). Paginación `editoriales/…/pagina/N/`: sin rotos. Huérfanas del sitemap no profundas (páginas, editoriales): 0.

## Sin cubrir / pendiente
- El BFS se cortó en 3000 URLs con 28 520 en cola: huérfanas de fichas/autores del sitemap no verificadas (exigiría rastreo completo).
- El arreglo solo se verifica en local con test unitario; la web publicada lo recogerá en la próxima construcción.
- Otras rondas abiertas (#2325 fichas, #2326 datos, #2334 Goodreads) no se han tocado.
