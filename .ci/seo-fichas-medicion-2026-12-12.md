# Medición SEO de fichas: enlazado interno y sitemaps (12/12/2026)

Solo medición; no se ha cambiado ningún contenido ni workflow. Base: `origin/main` c47624d, fichas generadas con `scripts/build-reading-catalogue.py` en una copia temporal (las fichas viven en `/recomendaciones/libros/` y `/recomendaciones/autores/`). Script nuevo y de solo lectura: `scripts/medir-enlaces-fichas.py` (biblioteca estándar; ~5 min con 28.388 HTML).

## 1) Enlazado interno

| | Libros | Autores |
|---|---|---|
| Fichas | 24.135 | 3.508 |
| Entrantes (mín / mediana / máx) | 1 / 3 / 1.445 | 3 / 10 / 563 |
| Salientes (mín / mediana / máx) | 35 / 36 / 58 | 32 / 39 / 529 |
| Huérfanas (0 entrantes) | 0 | 0 |
| Con un solo entrante | 6.762 (28 %) | 0 |
| Inalcanzables desde la portada | 0 | 0 |
| Profundidad máx. desde `/` | 3 (128 a 2, 24.007 a 3) | 3 (98 a 2, 3.410 a 3) |
| Relacionados (mín / mediana / máx) | 12 / 12 / 12 | no aplica (0) |
| noindex | 0 | 0 |

Conclusión: no hay fichas huérfanas ni profundidad excesiva. Único punto débil: 6.762 libros (28 %) tienen un solo enlace entrante; candidato a mejora futura (más relacionados inversos), pero no es un arreglo claro y se deja sin tocar.

## 2) Sitemaps

- Ya está segmentado: `sitemap.xml` es un `<sitemapindex>` con 30 hijos (`sitemap-autores`, `sitemap-editoriales`, `sitemap-libros-<inicial>` con partición numerada automática si pasan de MAX_URLS/MAX_BYTES). 28.372 URLs en total; el mayor hijo probado (`autores`) pesa 409 KB y 3.545 URLs, lejos de los límites (50.000 URLs / 50 MB).
- `lastmod` real: sale del `dateModified` del JSON-LD, nunca de la fecha del fichero. 28.338 de 28.372 URLs lo llevan (34 sin fecha, se omite a propósito); 61 fechas distintas entre 2026-06-10 y 2026-12-11, sin un valor único para todo el sitio. Fecha más repetida: 2026-12-07 (7.807 URLs).
- Nota: el `sitemap.xml` plano de 3.431 URLs que hay en el checkout principal de David es antiguo (el checkout está desfasado respecto a `origin/main`); no es lo que se publica.

## Fallos / pendientes

- Sin PR de arreglo: no hay nada roto que corregir. Se propone esta PR solo con el script y este informe.
- Pendiente opcional: bajar los 6.762 libros con un solo entrante (enlaces desde autor/género/editorial o relacionados recíprocos).
- Comprobación no hecha: que el sitemap publicado en producción coincida con el generado aquí (no se ha consultado la web).

## Para continuar

"Lee .ci/seo-fichas-medicion-2026-12-12.md. Tarea única: subir los entrantes de los libros con un solo enlace entrante (6.762) añadiendo relacionados recíprocos en `build-reading-catalogue.py`; mide antes/después con `scripts/medir-enlaces-fichas.py --root <copia generada>`."
