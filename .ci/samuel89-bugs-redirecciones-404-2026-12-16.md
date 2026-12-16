# Ronda 89: URLs, redirecciones y 404 (samuel89, 2026-12-16)

Rama `samuel89/bugs-redirecciones-404`. Recorrido: `node qa/urls-redirecciones-404.mjs <publicada|local> <informe.json> [muestra]`.

## Comprobado en la web publicada

- Las 31.492 URL de los 36 sitemaps hijos: todas 200 sin redirección y con `canonical` igual a la URL del sitemap.
- Variantes en ~150 rutas (sin barra, `index.html`, `?utm_*`, `?` vacío): un solo salto como mucho y canonical correcto.
- 10 rutas inexistentes (páginas, `/libros/`, `/recomendaciones/`, `.html`, assets, data): todas 404 real, no 200.
- La 404: con estilos, `noindex`, enlaces útiles y botón del asistente; sin solape ni desborde en 390 px.
- 60 fichas de `recomendaciones/libros/` (sin portada, sin precio, novedad, clásico, saga, azar) en móvil: 200, sin imágenes rotas ni desborde. Un 429 de analítica externa en una carga: no es de la web.
- Sin `_redirects` en el repo (redirecciones en Cloudflare, no se tocan).

## Fallos

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Los bots (Telegram/Discord) enviaban a `/lecturas/` (404) en cada libro y en «hay N más» | `curl -I https://davidportodiaz.com/lecturas/` → 404; `data/bot-books.json` tenía `web: …/lecturas/#q=` | `/lecturas/` es una fixture noindex que no se publica; el builder del índice y `book-finder.mjs` seguían apuntando a ella | `scripts/build-bot-index.py` enlaza a la ficha (`/recomendaciones/libros/<slug>/`); textos de `book-finder.mjs` y del worker a `/recomendaciones/`; `data/bot-books.json` ajustado en sitio | `tests/test_bot_books_enlaces.py`, `tests/test-book-finder.mjs` |
| El índice de los bots conservaba 36 libros ya retirados (ficha 404) | probar los 1.841 `web` del índice: 36 daban 404 (`borrador` en el catálogo) | índice commiteado desfasado del catálogo | quitados (1.805 libros, todos 200 en publicada) | `tests/test_bot_books_enlaces.py` (todo id publicado) |
| La 404 en escritorio: el «404» gigante pisa «DIRECCIÓN NO ENCONTRADA» | abrir `/x-no-existe/` a 1280 px en primera visita (tipografía de respaldo por `font-display: optional`) | `line-height:.72` en `.findability-folio`: la base del numeral cae fuera de su caja | `padding-bottom:.16em` en la regla; `v1-findability.css?v=5` | `tests/test_404_folio_no_solapa.py` + captura comparada |
| `/Cuaderno/`, `/LIBROS/` (mayúsculas) dan 404 | `curl -I https://davidportodiaz.com/Cuaderno/` | el alojamiento distingue mayúsculas y no hay `_redirects` | `assets/404-redirect.js` reenvía a la ruta en minúsculas (sin bucle) | `tests/test-404-redirect-mayusculas.mjs` (falla con el JS anterior) |

## Sin arreglar / pendiente

- Las mayúsculas siguen devolviendo estado 404 (el reenvío es del lado del cliente): un 301 real solo se consigue en Cloudflare, que no se toca.
- `data/bot-books.json` está desfasado respecto al catálogo (1,7 MB, 1.805 libros frente a 26.125 publicados): regenerarlo con el builder produce 25 MB y rompe `test-book-finder` (búsqueda por autor). Decisión de producto pendiente; aquí solo se corrigieron enlaces y retirados.
- `/recomendaciones/libros/` (índice sin página) da 404 y aparece solo en docs; `/cuaderno/nueva-pieza/` es un ejemplo de docs.
- No ejecutados en local (worktree ligero, falta `sitemap.xml` generado): `scripts/check-asset-versions.py`, `tests/test-404-indexation-regression.py`. Que los pase la CI.
- El recorrido contra publicada marcará `404-mayusculas-sin-reenvio` hasta que se despliegue el JS nuevo.
- PR abiertas relacionadas: ninguna cubre estas zonas (revisado `gh pr list`; #2334 trata el enlace a Goodreads, no estos).
