# SEO invisible: descubrimiento e indexación (11/12/2026)

## Cifra de partida (producción, 11/12/2026)
- Sitemap: 30 hijos, 27 375 URL únicas (23 137 libros, 3 409 autores, 470 editoriales, 359 páginas). Muestra de 500: 0 fallos (200, canónica propia, index).
- llms.txt: la cifra de 12,8 MB está obsoleta. `/recomendaciones/llms.txt` pesa 7,5 KB (índice) y hay un fichero por género (~0,5-1,1 MB). Los 75 enlaces responden 200. La raíz `/llms.txt` y `/llms-full.txt` apuntan al índice.
- Enlazado: el hub de autores y el catálogo están paginados (36 y 242 páginas) con saltos de 10 en 10; cualquier página queda a 2-3 clics. No hay huérfanas por estructura. IndexNow ya corre tras cada despliegue.
- GSC (08/11-05/12, run 47874538142): 7 149 clics, 349 805 impresiones, CTR 2 %, posición 8,5. De 46 URL inspeccionadas, 7 «Google no reconoce» (autores) y 2 «Descubierta: sin indexar»: es presupuesto de rastreo, no un fallo técnico.
- **Hallazgo:** 18 278 de 23 137 fichas publicadas (79 %) no tienen sinopsis. Su meta description era la descripción base de la carga, cortada con «…»: «X, de Y. Edición de Z en castellano, en tapa blanda. Consta de 240 páginas. La editorial la incluye en…».

## Cambio (rama seo/meta-ficha-sin-sinopsis)
`book_meta_description`: sin sinopsis real, usa `edition_meta`: «Título, de Autor: tapa blanda, 240 páginas, Editorial, ISBN 978…». Entera, ≤160, única, con ISBN, sin «…». Con sinopsis no cambia. No cambia nada visible.
Medido en local sobre las 18 278: máximo 160, 0 por encima, 18 278 únicas.

## Cómo medir el efecto
Fecha de despliegue: la de fusión de la PR (anotarla aquí). Comparar en GSC, a 28 días, CTR e impresiones de fichas sin sinopsis (grupo cambiado) frente a las que tienen sinopsis (control). Partida: CTR global 2 %; el CTR de cada grupo hay que sacarlo de la exportación por página.

## Pendiente / a consultar con David (visible)
- Enlaces nuevos hacia autores con una sola ficha (módulo «Más del autor» o «Autores parecidos»): sube el enlazado interno hacia las URL que Google no reconoce. Visible: consultar.
- Las 18 278 fichas sin sinopsis son contenido fino; la puerta de indexación por puntos (noindex a las más pobres) concentraría el rastreo. Decisión de David.
- Las portadas (og:image) se sirven desde davidpd89.github.io, no desde el dominio; no entran en Google Imágenes del sitio. Toca almacén y Cloudflare: no se ha tocado.
- Las páginas HTML salen sin ETag ni Last-Modified (`max-age=0, must-revalidate`): Googlebot no puede hacer GET condicional. Es Cloudflare: no se ha tocado.

## Verificaciones
- tests/test_reading_catalogue_geo.py (3 nuevos) y editorial_shouting, amazon_published_copy_smoke: verdes en local.
- test_reading_card_contract (2) y test_reading_full_synopsis_taxonomy (1) fallan en local solo porque leen HTML generado que no está en git (ADR 0002); la CI de la PR los ejecuta con la generación.

## Estado 11/12 12:55
- PR #2108 fusionada el 11/12/2026 12:31 UTC (10 obligatorios verdes). Fecha base para medir en GSC: 11/12/2026 (comparar a 28 días).
- Despliegue: «Generados en main» en curso y «Deploy Pages» pendiente; producción aún con la meta antigua (ficha de prueba tres-dias-y-tres-noches-9787525225712). Falta verificar que sale «… ISBN 9787525225712.».
