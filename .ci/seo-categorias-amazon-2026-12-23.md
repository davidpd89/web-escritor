# Páginas SEO por categoría de Amazon — 23/12/2026

Rama `seo-categorias-amazon-1223` (worktree `.worktrees/seo-categorias`). Decisión de David 23/12.

## Cambios
- `scripts/build-reading-catalogue.py`: `build_amazon_categories` (árbol de `data/reading-amazon-rutas.json`, #2728),
  `render_category`, `render_categories_index`, registro, limpieza de páginas caducadas (noindex y vuelta al catálogo)
  y bloque «Ver categorías de libros» en el mapa del sitio. El índice de géneros enlaza a `/recomendaciones/categorias/`.
- URL: `/recomendaciones/categorias/<tipo>/` y `/recomendaciones/categorias/<tipo>/<género>/`, más el índice.
- `config/categorias-amazon-seo.json`: mínimos (20 libros publicados y 5 autores), exclusiones (Universitarios,
  Sociedad, «Infantil (edad sin indicar)», cajones de poesía y teatro), 15 equivalencias con géneros propios y títulos.
- Contenido de cada página: H1 = consulta natural («Manga en español», «Libros infantiles de 6 a 8 años»), intro de una
  o dos frases solo con cifras (libros, autores, editoriales, novedades de 30 días, próximos, 3 autores con más libros),
  subgéneros o géneros con recuento, Novedades (12), Próximos (12), Más recientes (24), autores con más libros (10),
  3 preguntas frecuentes respondidas con datos (sin FAQPage), categorías relacionadas (8).
- JSON-LD: CollectionPage + ItemList (la lista del HTML, en su orden) + BreadcrumbList.
- Sin canibalización: si la categoría tiene la misma intención que un género con página (`/generos/…`), no hay URL
  nueva y se enlaza al género (p. ej. Novela > Fantasía → /generos/fantasia/; Infantil y juvenil → /generos/infantil/).
  En Cómic y manga e Infantil y juvenil el mismo nombre no basta (cómics de terror ≠ libros de terror).
- Publicación: `publish-reading-refresh.allowed_path`, `ci_content_lane` y `materializar_generados.FUENTES` (la config).

## Resultado con el catálogo real (26.039 libros publicados)
- **38 páginas de categoría nuevas + 1 índice = 39 URL nuevas.** 5 de tipo (Novela, Historia y ensayo, Estudio y
  trabajo, Ocio y viajes, Salud y crecimiento) y 33 de género (12 de cómic y manga, 4 por edad infantil/juvenil,
  5 de cocina, 3 de novela, 3 de estudio, 2 de poesía, 2 de ocio, 1 de salud, 1 de teatro).

## Verificado (local)
- `tests/test_paginas_categoria_amazon.py` (6: umbral, equivalencias, exclusión, ItemList = HTML, title ≤ 75,
  sitemap solo con páginas, rutas publicables, contrato de la config) y los 4 de «antes de cada push»: 60 pasan.
- Prueba de humo con el catálogo real: árbol, 38 páginas, render de Novelas, Manga en español y 6-8 años e índice.

## No verificado / pendiente
- Build completo (`render_outputs`), Pagefind y QA de navegador: los cubre Actions; no esperé CI (norma).
- Las fichas de libro siguen enlazando sus etiquetas de Amazon al catálogo con `#…`; enlazarlas a la página de
  categoría cuando exista daría enlazado interno desde ~26.000 fichas (tarea aparte: cambia todas las fichas).
- Medir en Search Console 8-12 semanas (impresiones, consultas, solapes) antes de bajar a subgénero (231 con ≥20).

## Fuentes
- GPT High con búsqueda (23/12): https://chatgpt.com/c/6b2bec24-e8fc-83eb-9f69-e1f6ecc09e30 (sin volúmenes de
  búsqueda reales: Trends dio 429; ranking por estudios de FGEE, Bookwire y Amazon). Edge 9263 estaba cerrado: lo abrí
  con su perfil y lo cerré al terminar.
