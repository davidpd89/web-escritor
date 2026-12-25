# Repaso final de davidportodiaz.com como lector — 25/12/2026

Encargo de David (25/12): dejar la web terminada. Revisada la web publicada en móvil (390 px) y escritorio con
páginas al azar, contrastadas con los datos de main (`3141227b897`, luego rebasado sobre `f535af2c744`).

## Cómo se ha revisado

- URLs sacadas de los 37 sitemaps (31.234). Dos muestras al azar estratificadas por género y año (semillas
  `1798232810` y `1798233746`): **50 fichas de libro, 30 de autor y 20 de editorial**. En cada una: HTTP, title,
  description, canonical, JSON-LD (Book, ISBN, autores), h1, fecha, precio de cada formato, autor y editorial enlazados,
  saga, valoración de Amazon reciente, sinopsis entera, textos cortados, frases raras o repetidas, alt de imágenes, y
  **2.164 enlaces e imágenes** comprobados (ninguno roto).
- Navegador (un Chromium headless sin extensiones, cerrado al acabar): 37 páginas × 2 vistas (10 fichas, 4 autores,
  3 editoriales, catálogo con 10 combinaciones de filtros, próximos lanzamientos, atlas, concursos, herramientas,
  contador de palabras, asistente, 404, índices de autores y editoriales, portada) y 10 búsquedas en móvil.
  Sin desbordes a 390 px, sin imágenes rotas y sin errores de consola (salvo el propio 404 en la página de error).
- Scripts usados (no versionados): `auditar.py` (HTTP frente a datos) y `navegar.py`/`buscar.py` (Playwright).

## Lo que cuadra (comprobado)

Precio y formatos (50/50 fichas), fecha de publicación, valoración de Amazon reciente, sinopsis completa (salvo
titulares en mayúsculas que se quitan a propósito), JSON-LD válido con ISBN, canonical y description en todas.
Contadores del catálogo = datos publicados: próximos 2.166 (= libros futuros con ficha), filtros por género y formato,
búsqueda por título/autor/ISBN (tolkien 30, sanderson 22, ISBN exacto 1). La etiqueta «Novedad» de una ficha futura
va `hidden` y la pone el JS. Los 4.658 libros sin ficha son los de portada provisional (regla `en_la_web`) y ningún
enlace interno lleva a ellos. Las 68 editoriales del índice que no están en el sitemap llevan `noindex` a propósito.

## Fallos por número de páginas afectadas

| # | Clase de fallo | Ejemplo (URL · se ve → debería) | Páginas | Estado |
|---|---|---|---|---|
| 1 | Autor sin enlace (no tiene página) | `/recomendaciones/libros/el-futuro-de-nuestra-mente-…/` · «Michio Kaku» sin enlace (`/autores/michio-kaku/` da 404) | ~14.000 fichas (cálculo aproximado por slug) | #3134 (página para todo autor) ya está en main; **falta verlo tras el despliegue** |
| 2 | La «Descripción de la edición» repetía el título crudo de Amazon | `/recomendaciones/libros/nacemos-para-florecer-…-9788411214797/` · «…contemplativa: 1 (En órbita), de…» → «…contemplativa, de…» | 10.802 fichas, más sus tarjetas, el JSON-LD y el RSS | **Arreglado** (commit local, ver abajo) |
| 3 | Editorial sin enlace (sello sin página) | `/recomendaciones/libros/dracula-de-miedo-…/` · «Edebé» sin enlace (404) | 10.763 libros | #3142 (ficha para todo sello) ya está en main; **falta verlo tras el despliegue** |
| 4 | Título crudo en la lista «Libros de este sello» de `/editoriales/<sello>/` | `/editoriales/tres-hermanas/` · «Cartas de Sylvia Plath, Vol IV (1956-1959): 8 (Otros mares)» | 2.536 libros listados | **Arreglado** (`reading_publisher_links.py`) |
| 5 | Sello con razón social o nombre largo en la descripción | «Edición de Palmito Books, S.l.» / «Editorial Kairós SA» → como en la ficha | 2.018 fichas | **Arreglado** |
| 6 | Tarjeta sin sinopsis ni texto propio enseña la descripción base; en una página de sello se lee ×N «Edición de X en castellano, en tapa blanda.» | `/recomendaciones/editoriales/editorial-hidra/` | 339 libros | Diseño (vaciar la tarjeta o poner otra cosa): **solo anotado** |
| 7 | `<title>` de más de 70 caracteres (Google lo corta) | `/recomendaciones/autores/chimamanda-ngozi-adichie/` (72), `/recomendaciones/editoriales/editorial-universidad-de-granada/` (73) | 7 de 50 páginas de autor/editorial de la muestra (≈ nombres de más de 17 letras) | Plantilla SEO: **solo anotado** |
| 8 | Biografía de autor con el título crudo de Amazon | `/recomendaciones/autores/anna-teixidor/` · «…Cambrils: 8 (Primera Página)», publicada el… | sale de `data/reading-authors.json` y `data/reading-author-texts/` (8 ficheros con el patrón) | Ficheros de autores con trabajo abierto: **no tocado** |
| 9 | Sinopsis cortada en origen (solo hay la breve y acaba en «…») | `/recomendaciones/libros/los-diarios-de-emma-m-lion-7-suma-9791388163852/` | 24 fichas | Falta releer la sinopsis completa de la fuente: **pendiente** |
| 10 | Materia con preposición: «La editorial la incluye en para padres / en de 0 a 3 años» | `/recomendaciones/libros/ninos-ancestrales-9788413445564/` | 8 fichas | **Arreglado** («…en su sección «para padres».») |
| 11 | La búsqueda solo mira título y autor; «Ñu» se pliega a «nu» y da 2.687 libros | `/recomendaciones/#q=segunda guerra mundial` → 9 (en las sinopsis hay 50) | buscador | Diseño: **solo anotado** |
| 12 | Índice de autores dice «3.904 autores» y el sitemap tiene 4.176 páginas de autor | `/recomendaciones/autores/` | 1 | Probablemente se mueve con #3134: **mirar tras el despliegue** |

No son fallos (descartados tras mirarlos): h1 «El gran Gatsby · F. Scott Fitzgerald · Penguin Clásicos» (desambigua
títulos repetidos, `book_headings`); «…» al final de las tarjetas (corte a propósito, 23/12); «Impresiones de Viaje...»
(título original).

## Arreglado (commit local `Fichas: la descripción de la edición con el título y el sello como los ve el lector`)

- `scripts/build-reading-catalogue.py`: `base_description()`; `synopsis()` la usa cuando el libro solo tiene la
  descripción base. Pone el título como lo da `display_title` (igual que el h1), el sello del campo `editorial` si es el
  mismo según `publisher_key`, y arregla «la incluye en para…». No toca la sinopsis de la editorial. Medido sobre el
  catálogo entero: cambia el texto de 12.040 fichas.
- `scripts/reading_publisher_links.py`: lista «Libros de este sello» con `display_title`.
- Pruebas: `tests/test_descripcion_base_limpia.py` (6, nueva) y `tests/test_reading_publisher_links.py` (+1).

## Verificaciones

- En verde en local: los 4 obligatorios de la norma, `test_descripcion_base_limpia`, `test_reading_publisher_links`,
  `test_reading_catalogue_geo`, `…_publishers`, `…_display_title`, `…_editorial_shouting`, `…_title_campana`,
  `…_title_edition_label`, `…_title_editorial`, `test_titulo_dos_puntos`, `test_textos_renderizados_lector`,
  `test_reading_telegram`, `test_idioma_en_codigo`, `test_catalogo_amazon`, `test_modulos_con_evidencia`,
  `test_reading_affiliate_card_ux`, `test_reading_amazon_ajenos_bolsillo`; `import-reading-sheet.py --check` OK.
- `test_reading_card_contract` cae en local solo porque necesita la web construida (`recomendaciones/index.html`), que
  un worktree ligero no tiene: lo cubre Actions. La puerta previa pide 351 contratos (>50): lo cubre Actions.

## Sin push: main en rojo

«Contratos en main tras fusionar» lleva rojo desde las 12:10 (último completado: run 51853999158). Causa:
`build-reading-catalogue.py --check` → «isbn-9783986612665: obra duplicada (igual que isbn-9783986612672)», True Crime
Best of, entrado con la carga del 25/12. Reproducido en esta rama rebasada sobre `f535af2c744`. Lo arregla **#3139**
(abierta, con auto-merge, checks en marcha). Según la norma, no se empuja con main en rojo: la rama queda **lista en
local**, en `.worktrees/repaso-final-1225`, rama `fix/repaso-final-web-2026-12-25`.

## Pendiente

1. Cuando main esté verde (#3139 fusionada): rebasar, un push, `gh pr create` (lista) y `gh pr merge --auto --squash`.
2. Tras el despliegue: comprobar en real la ficha de Nacemos para florecer (descripción sin «: 1 (En órbita)» ni «SA»)
   y `/editoriales/tres-hermanas/`; comprobar que #3134 y #3142 dejan enlazados autor y sello (clases 1, 3 y 12).
3. Decisiones de diseño para David: clases 6, 7 y 11.
4. Datos: releer la sinopsis completa de las 24 fichas de la clase 9; biografías de autor con título crudo (clase 8)
   cuando acabe el trabajo abierto en autores.
