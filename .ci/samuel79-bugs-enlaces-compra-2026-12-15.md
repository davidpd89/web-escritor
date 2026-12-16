# samuel79 · enlaces de compra y precios, ronda exploratoria (15/12/2026)

Script: `qa/enlaces-compra-lector.mjs` (Playwright, chromium sin opciones, dpr 1) contra la web publicada, 49 fichas (novedad, clásico, saga, sin portada, sin precio, sin formatos) cruzadas con `data/reading-catalogue/libros/*.json`, más portada, `/recomendaciones/`, listado de autores y 8 fichas de autor; móvil 390x844 con toque real en 5 novedades.

## Fallos
| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| «Goodreads · ver opiniones» da 404 en fichas cuyo ISBN no está en Goodreads (4 de 49 fichas, p. ej. `blue-summer-haze-vol-1-9791388495212`) | Abrir la ficha y pulsar el enlace, o `curl -A Mozilla/5.0 https://www.goodreads.com/book/isbn/9791388495212` → 404 | `renderRatingBoxes` en `assets/reading-catalogue.js` construía `/book/isbn/<isbn>`, ruta que Goodreads responde con 404 si no tiene la edición | Apunta a `/search?q=<isbn>` (la misma URL que ya guardan los datos como «Buscar reseñas en Goodreads»); `reading-catalogue.js?v=95` | `tests/test_enlace_goodreads_ficha.py` (falla con el código anterior); `qa/catalogue-ratings-trust.mjs` actualizado (no ejecutado en local: exige páginas generadas) |

## Comprobado sin fallos (49 fichas)
Etiqueta `davidporto-21` en todo enlace de Amazon (salvo `amzn.to`, tienda de autor y reseñas, permitidos); ASIN/ISBN-10 de cada `/dp/` está en los datos del libro; búsquedas de Amazon contienen ISBN o título del libro; `rel` sponsored+nofollow+noopener y `target=_blank` en todos; sin fichas sin enlace de compra; sin botones duplicados dentro de una misma tarjeta; formato de precio `1.234,56 €` y cada precio mostrado está en los datos (y viceversa); sin errores de consola ni 4xx/5xx propios; el toque en móvil abre pestaña; ningún enlace externo (salvo Goodreads arriba) da 404.

## Sin arreglar / aclarado
- Botones repetidos de «Kindle Unlimited/Audible prueba» en `/recomendaciones/`: uno por tarjeta, por diseño.
- Mismo libro en varias tarjetas del listado de autores (coautores): esperado.
- Bluesky devuelve 404 a HEAD pero 200 a GET: falso positivo, descartado.
- No se capturaron pantallazos: ningún hallazgo visual (solapes) en las comprobaciones DOM; no revisado a ojo.
- Muestra de 49 y no de 60: algunos grupos (p. ej. sagas y sin formatos) tienen pocos libros publicados con ese criterio.
- PR abiertas de la zona: ninguna sobre Goodreads (`gh pr list`).

## Pendiente
- Ejecutar `qa/catalogue-ratings-trust.mjs` con el sitio generado (lo hace CI).
- Opcional: ampliar a 200 fichas con `node qa/enlaces-compra-lector.mjs https://davidportodiaz.com 40`.
