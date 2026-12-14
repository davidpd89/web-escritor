# Informe samuel34 — rondas GPT 6-10 sobre la web real (14/12/2026)

Informes de cada ronda (medición real + respuesta de ChatGPT Instant + lo que comprobé yo): `.ci/gpt-ronda-6..10-2026-12-14.md`.

## Hecho
- **#2272 FUSIONADA** — Catálogo sin JS: el `<noscript>` de /recomendaciones/ y de cada página del listado enlaza ahora a géneros, autores, editoriales y novedades (antes solo «saltar a la página N» y «los filtros requieren JavaScript»). Test `tests/test-reading-catalogue-noscript-explorar.py`. Rebase sobre main (conflicto con el noscript de #2250) incluido.
- Dentro de #2272: arreglado un rojo heredado de main, `test_reading_formats.test_missing_formats_link_to_their_store_not_a_bare_buscar` (#2255 comprobaba el enlace sin precio también en la tarjeta, que #2250 dejó sin hueco). Ahora afirma: tarjeta sin enlaces `data-missing-format`, ficha con ellos.
- Popup de newsletter: no se abre si el foco está en un campo de texto, filtros, buscador o paginación del catálogo (se vuelve a intentar en el siguiente scroll). `newsletter-popup.js` v9→v10 con `bump-asset-version.py`; test `tests/test-newsletter-popup-focus-guard.mjs`. PR #2278 (auto-merge activo al cerrar; CI en curso).

## Comprobado sobre el índice del catálogo sin JS (objetivo 3)
- Páginas rastreables `/recomendaciones/pagina/N/` con canonical, rel=next/prev y título propio (262 páginas, 25.127 libros: las cifras 23.137/242 de la ronda 7 eran del informe del 11/12).
- Los filtros siguen deshabilitados sin JS (`fieldset disabled`): no hay búsqueda sin JS. Rastreo por filtro principal resuelto con las páginas estáticas `/recomendaciones/generos/`, `/autores/`, `/editoriales/`, `/novedades-de-la-semana/`, ahora enlazadas desde el noscript.

## Descartado tras comprobar (no se hace)
- Poster del vídeo de portada: ya existe (`hero-tinta-poster.webp`). Caché larga de recursos versionados: es de Cloudflare, no se toca.
- `WebSite.potentialAction` (SearchAction): Google lo retiró; no se añade.
- `Offer.availability` inventada y `Book`+`Product`/`workExample`: no.
- Editorial: ya lleva `about: Organization` con `url` y `sameAs` Wikidata (#2252).

## Propuestas visuales para David (no aplicadas)
- Portada y ficha de tarjeta del catálogo: el título/portada enlazan a Amazon y la ficha propia es solo «Ver ficha» en pestaña nueva; GPT propone que portada y título lleven a la ficha propia (ya se hizo en #2079 y se revirtió en #2101): decisión tuya.
- Buscador sin JS: formulario GET a una página de resultados (Pagefind ya existe en otras zonas).
- Índices de autores/editoriales de 335 KB y 239 imágenes: paginar o abreviar (cambia la maquetación).

## Pendiente (siguiente sesión, tarea concreta cada una)
1. Capitalización rota de títulos (ronda 8): 493 de 25.215 títulos con «Y La En De» en mayúscula y «Sra.smith» pegado; afecta a title, H1 y JSON-LD. Arreglar en origen con detector (propuesta de GPT en la ronda 8) y test. Toca la carga: coordinar con quien lleve los reparadores.
2. Minificar CSS/JS de portada (≈17+17 KiB) y `preload="auto"` del vídeo (ronda 6); cuidado con la puerta de presupuestos.
3. Portadas servidas desde github.io con caché corta (ronda 8): depende de Cloudflare/CDN, no se toca sin David.
4. Medidas de Lighthouse hechas con la máquina cargada (ruido alto): repetir en frío antes de dar cifras antes/después.

## Verificaciones
- #2272: CI completa en verde (merge gate) antes de fusionarse. Test de noscript y `test_reparar_en_origen` en local OK.
- Popup: `node tests/test-newsletter-popup-focus-guard.mjs` OK; `check-asset-versions` lo ejecuta la CI (en local tarda >10 min).
- No se midieron cifras antes/después de rendimiento (no hubo cambio de rendimiento).

## Prompt para seguir
«Lee norma-corta.md y .ci/samuel34-rondas-gpt-2026-12-14.md; haz solo el punto 1 de Pendiente (capitalización de títulos en origen, con test), PR con auto-merge y informe breve.»
