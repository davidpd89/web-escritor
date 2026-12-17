# Ronda 87: compartir, pestaña y metadatos sociales (2026-12-16)

Base: sitio publicado. Recorrido Playwright (`qa/compartir-metadatos-browser.mjs publicada`): 80 páginas variadas
(portada, autores, editoriales, géneros, listas, herramientas, legales) + 60 fichas repartidas por el sitemap + una 404.

## Comprobado (0 hallazgos reales)
- title único, sin entidades, sin «David Porto» duplicado, sin partes repetidas, <= 75 caracteres.
- meta description presente, única, 50-320 caracteres, sin entidades.
- og:title/description/image/url y twitter:card presentes; og:image responde 200 con tipo image/*;
  en fichas la og:image es la portada que muestra la página (mismo ISBN).
- canonical == og:url y en la misma ruta; icon, apple-touch-icon y manifest responden 200.
- 8 feeds (cuaderno, novedades, 6 géneros): XML válido, sin & sin escapar, 12 enlaces por feed muestreados con 200.
- Botones de compartir: ninguno con URL ajena ni con undefined/null.

## Fallos
| fallo | reproducir | causa | arreglo | test |
|---|---|---|---|---|
| (ninguno en la web) | script anterior | — | — | el script queda como regresión |

Falsos positivos del propio script, corregidos: comparaba la portada de 320 px con la og:image (y la regex recortaba
el ISBN), y contaba la consola de la 404 esperada.

## No comprobado
- Pruebas con la base local (4173): no se levantó servidor; solo publicada. Capturas: no hubo nada raro que mirar.
- Zonas de otras PR abiertas no se tocaron (#2334 Goodreads, #2338 textos, #2336 buscador).

Continuar: «ronda 87 cerrada sin fallos; lanzar `node qa/compartir-metadatos-browser.mjs local` si hay servidor».
