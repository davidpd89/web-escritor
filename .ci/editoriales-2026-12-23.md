# Editoriales: revisión con los datos nuevos (23/12/2026)

Rama `feat/editoriales-revision`. Prioridad de David del 22/12: «editoriales». Continúa el trabajo sin commit de una
sesión anterior que se cortó en este mismo worktree (tarjeta común y clave de sello compartida), rebasado sobre
`origin/main` (479d5257d20).

## Medición (datos de main, 23/12)

| Medida | Valor |
|---|---:|
| Sellos registrados (catálogo + directorio publicado) | 764 + 150 = 914 (763 tras quitar el duplicado) |
| Con página (≥1 libro publicado) | 890 |
| Sin libros (sin página) | 24 |
| Con 1 libro / 2 libros | 10 / 9 |
| Páginas finas (`noindex,follow`, fuera de sitemap y búsqueda) | 19 (todas las de 1-2 libros: ninguna tiene texto propio ni próximos) |
| Con texto propio (`data/reading-publisher-texts/`) | 0 (la carpeta no existe aún en main) |
| Con imagen (portada del más vendido, #2704) | 890 |
| Con grupo (no independiente) | 212 |
| Con fuente que no es tienda (web oficial o directorio) | 177 |
| Duplicados por grafía (`publisher_key`) | 1: «Maeva Ediciones» (catálogo, 0 libros) = «Ediciones Maeva» (directorio, 48) |

Páginas finas: se quedan como ya hace el builder (`noindex,follow`, los libros siguen enlazándolas; se indexan solas al
crecer). No se fusionan: no hay un sello «padre» fiable al que mandarlas.

## Cambios

1. **Una sola tarjeta de libro**: `book_card()` en `build-reading-catalogue.py` la usan el catálogo (y sus géneros y
   vistas) y la ficha de sello (libros, próximos y novedades). Fuera la lista propia (`ul.catalogue-author-books`) en
   las fichas de sello. La rejilla lleva `data-pagefind-ignore` para no meter sinopsis en los extractos. Sin diseño
   nuevo: mismo marcado y CSS del catálogo.
2. **Un solo detector de duplicados**: `publisher_key` pasa de `catalogo_amazon.py` a
   `reading_catalogue_publishers.py`. Lo usan la carga (`publisher_key_index`), el alta de fichas
   (`catalogue_publisher`, que ahora no crea un sello con la clave de otro del directorio o del registro, y suma la
   fuente al existente) y el contrato de `data/reading-publishers.json` (rechaza dos sellos con la misma clave).
3. **Ingesta**: antes de crear una ficha, `directory_slug_by_key` enlaza el libro al sello del directorio con la misma
   clave (si es único). Sin esto, el libro de «Maeva Ediciones» se habría rechazado.
4. **Dato reparado**: fuera `maeva-ediciones` de `data/reading-publishers.json` (0 libros; su libro ya apunta a
   `maeva`). `data/editoriales-wikidata.json` y `data/content-registry.json` aún lo citan: los regenera su
   automatización (`editoriales_wikidata.py emparejar` necesita `editoriales-wikidata-fuente.json`, que no está aquí).

## Tests

- Nuevos: `tests/test_reading_publisher_card.py` (la ficha pinta `book_card`, un solo componente, contrato por grafía,
  y en datos reales ningún sello del catálogo repite clave con el directorio); en
  `tests/test_reading_catalogue_publishers.py`, grafías del mismo sello y enlace por clave (único, ambiguo, desactivado).
- Ajustados: `test_reading_publisher_pages.py` y `test_reading_publisher_thin.py` (los libros sintéticos llevan
  sinopsis, que pide la tarjeta).

## Verificaciones

- Comprobado en local: 59 ficheros de test relacionados (publisher_key, render_publisher/render_hub, alta de sellos,
  cuarentena, ingesta) uno a uno, más los 4 obligatorios antes de push: verdes, salvo tres ficheros que leen el HTML
  generado (`test_reading_catalogue_isbn_search_smoke`, `test_reading_catalogue_navigation_ux`,
  `test-portadas-preconnect`), porque el worktree parcial no lo tiene (se copió uno viejo como plantilla). Los cubre la CI.
- `test_relink_reanudacion` exige `--basetemp` bajo `%TEMP%`: con el tmp por defecto da PermissionError (entorno, no código).
- `puerta_previa.py --lista`: 134 contratos (>50), no se corre en local; la cubre Actions.
- Pendiente: CI de la PR #2735 (lanzada, no comprobada).
- Aviso de método: `git reset --soft origin/main` dentro de un worktree es peligroso: otro trabajador hizo fetch, el
  `origin/main` compartido avanzó y el commit se llevó 134 ficheros ajenos. Se rehízo sobre la base fija (479d5257d20).

## Pendiente / consultas a David

- **Texto propio de sellos: 0 de 890.** El prompt con evidencia de Amazon (#2707) está en main, pero no hay ninguna
  ficha generada en `data/reading-publisher-texts/`. Hace falta lanzar `scripts/reading-publisher-texts.py` (tarea aparte).
- **Diseño (consulta)**: la ficha de sello usa ahora la rejilla del catálogo tal cual. Lo único que no se trae es el
  marcado de portadas apaisadas sin sombra (`markWideCover`), que vive en el JS del catálogo: ¿se quiere también en
  las fichas de sello y autor?
- Las fichas de **autor** siguen con su lista propia (`list_book`); unificarlas con `book_card` sería la siguiente tarea.
- #2703 (sin portada fuera de la web) sigue abierta; no se ha tocado.
