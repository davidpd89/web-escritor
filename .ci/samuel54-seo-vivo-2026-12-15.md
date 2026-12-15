# Auditoría SEO en vivo – davidportodiaz.com (2026-12-15)

Script repetible: `.ci/samuel54-auditoria-seo-vivo.py` (`python -I .ci/samuel54-auditoria-seo-vivo.py 400 salida.json`; ~5 min, 0,25 s de pausa, respeta 429/Retry-After). Semilla fija (54).

## Comprobado
Sitemap vivo: 40 sitemaps → 30.913 URLs (26.125 libros, 3.918 autores, 150 sellos, 35 géneros, 685 otras). Muestra estratificada: 504 URLs (338 libros, 51 autores, 40 sellos, 35 géneros, 40 otras; mínimo 40 por clase pequeña).

| Comprobación | Resultado en 504 URLs |
|---|---|
| HTTP final | 504 × 200, 0 redirecciones |
| noindex (meta o X-Robots-Tag) en URLs del sitemap | 0 |
| canonical | 0 ausentes, 0 que no apunten a sí mismas (barra final coherente) |
| title / description vacíos | 0 / 0 |
| title / description duplicados en la muestra | 0 / 0 |
| JSON-LD no parseable | 0 |
| h1 distinto de 1 | 0 |
| sameAs inválidos | 0 |
| hreflang | ninguna página lo usa (sitio monolingüe; nada que validar) |
| Libros con tipo Book | 338/338; con isbn y author: todos; **sin offers: 30 (8,9 %)** |
| Autores con Person/ProfilePage | 50/51; la excepción es una página de listado (`/autores/pagina/36/`, CollectionPage: correcto) |
| Sellos con Organization | 40/40 (en `about` del WebPage) |
| title > 60 car. | libros 157/338 (46 %), autores 44/51, géneros 31/35, sellos 26/40, otras 13/40 |
| description > 160 car. | libros 32/338, autores 3, géneros 3, sellos 1, otras 4 (casi todas 161-178) |

Huérfanas del sitemap: 60 páginas de género rastreadas → 1.539 fichas de libro enlazadas, **0 fuera del sitemap** (la muestra pedida de 50 no existe: no hay ninguna).

## Causas y decisión
- `title_largo` (clase grande): plantilla `Título · Autor` / `… | David Porto Díaz` supera 60 caracteres (típico 62-78). Es decisión editorial de plantilla y Google trunca por píxeles, no por caracteres; cambiarlo toca ~30.000 páginas. **No tocado; se anota.**
- `desc_larga`: `build-reading-catalogue.py:830` ya recorta a 160 en fichas de libro; los 32 casos son en su mayoría 161-165 (cuenta con otros descriptores o plantillas de otras páginas). Margen mínimo, sin impacto. **Anotado.**
- `book_sin_offers` (30 libros): `offers` es condicional (`if offer`) en `build-reading-catalogue.py:2720`; son libros sin oferta vigente (dato). **Anotado.**
- Sin cambio de código; #2306 (sellos finos noindex) no duplicada.

## Pendiente / no comprobado
- Solo se auditó una muestra (1,6 %), no las 30.913 URLs.
- El vivo tiene 150 sellos en sitemap; la despliegue de #2299/#2306 aún puede cambiar esa cifra: repetir tras desplegarse.
- Validación de sameAs es solo de formato (no se comprobó que respondan).
- Un primer pase tuvo falsos positivos de mi script (decodificación y Organization anidado en `about`); corregido en el script y repetido.
