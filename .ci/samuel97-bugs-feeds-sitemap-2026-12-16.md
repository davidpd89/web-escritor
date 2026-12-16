# Ronda 97 — feeds, sitemap y datos estructurados (samuel97, 16/12/2026)

Base probada: web publicada (https://davidportodiaz.com). Sin secretos.

## Resultado: ningún fallo reproducible en esta zona → no hay arreglo en builder

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| (ninguno) | `python qa/feeds-sitemap-jsonld.py publicada` y `node qa/jsonld-fichas-consola.mjs publicada` | — | — | `tests/test_qa_feeds_sitemap_jsonld.py` (guardas offline nuevas) |

## Comprobado
- Feed `cuaderno/feed.xml` (único RSS enlazado con rel=alternate): 200, XML bien formado, 6 entradas, pubDate RFC 2822, enlaces
  absolutos que dan 200, sin duplicados; la entrada con noindex (`sistema-de-magia-noveris`) queda fuera. `/assets/rss.xsl` 200.
- Feeds Pinterest (`assets/pinterest/feeds/*.xml`, 7): XML válido y sin `<item>` a propósito (puerta de publicación); no es fallo.
- Sitemap: índice + 36 hijos, 31 492 URLs, sin repetidas ni dentro ni entre hijos. Recorridos enteros los hijos de ≤400 URLs
  (páginas, editoriales, herramientas, atlas…) y 12 por hijo grande (2 288 URLs): todas 200 sin redirección, canónica = URL, sin
  noindex, sin `.html`, lastmod W3C y no futuro. 500 lastmod al azar = `dateModified` de la página. 34 URLs sin lastmod (política:
  se omite sin fecha editorial fiable). Ninguna URL bloqueada por robots.txt. Páginas del repo indexables ausentes del sitemap: 0.
- JSON-LD: 1 528 páginas (todas las de /páginas/ y editoriales, 20 autores, fichas): JSON válido, sin campos vacíos, ISBN con dígito de
  control correcto, `Book.url` = página. 400 fichas al azar: ISBN = el del slug, autor visible en la página, precios `offers`
  válidos en EUR, migas con posiciones y último elemento = la ficha. Playwright sobre 60 fichas repartidas por letras: 0 errores de
  consola, 0 respuestas 4xx/5xx, JSON-LD válido.
- Falsos positivos descartados: portada con `Book.url` de otros libros, antología «Al otro lado» con `contributor` y sin `author`,
  `h1` con la edición/editorial añadida (desambiguador de diseño) frente a `name` limpio.
- Antes de empujar: pytest de test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas y el nuevo → 45 OK.

## Sin arreglar / notas
- El RSS no lleva `atom:link rel="self"` ni `lastBuildDate` (aviso de validadores, no error); no se toca porque cambia salida en git y
  no es bug del lector.
- Zona de PR abiertas: #2333 (SEO técnico 1 500 URLs) cubre sitemap/canónicas; no se duplica, aquí solo feeds y JSON-LD.
- No se tocó ningún asset con `?v=`.

## Entregado
- `qa/feeds-sitemap-jsonld.py` (feeds, sitemap, JSON-LD; base `publicada|local`, informe a `qa-artifacts/<nombre>`).
- `qa/jsonld-fichas-consola.mjs` (Playwright, 60 fichas).
- `tests/test_qa_feeds_sitemap_jsonld.py`.

## Continuar
«Ronda 97 cerrada sin fallos en feeds/sitemap/JSON-LD; si David ve un fallo concreto, partir de qa/feeds-sitemap-jsonld.py.»
