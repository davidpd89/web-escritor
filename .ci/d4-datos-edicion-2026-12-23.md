# D4 tarea 8, parte visible: «Datos de la edición» en la ficha del libro (23/12/2026)

Rama `feat/d4-datos-edicion-visible`, apilada sobre `feat/datos-editorial-isbn` (p59, PR #2743, abierta) con
`origin/main` fusionado. Retoma de la ejecución atascada (pid 35752), que no había llegado a crear worktree ni PR.
Diseño: el aprobado por David el 23/12 (tablero «Tarea 8»). La maqueta no se ha podido abrir desde aquí (artefacto
sin acceso); se ha seguido la descripción del encargo.

## Cambios
- `scripts/build-reading-catalogue.py`
  - `edition_data_rows` / `edition_data_section`: sección «Datos de la edición» (sin «según la ficha de…») con, en este
    orden, Traducción, Título original (con año), Ilustración de cubierta, Prólogo o notas, Colección y Publicación
    (editorial + fecha de la edición). Fila sin dato no se pinta; sin filas, no hay sección. Va tras la sinopsis.
  - El ISBN deja de verse (fila «ISBN-13» fuera de «Más datos de la edición»). Sigue en el JSON-LD (`Book.isbn`) y en
    `<meta property="book:isbn">` (ya existían).
  - `sample_link`: «Empieza a leer» solo con `fragmento_url` https (fragmento oficial de la editorial); enlace, sin
    copiar texto.
  - Botón principal: «Ver en Amazon · precio» (antes «Comprar en Amazon · formato · precio»), mismo enlace de
    afiliado y `rel="sponsored nofollow noopener noreferrer"`. El nombre accesible empieza por el texto visible y
    añade el formato.
  - «Más datos de la edición» ya no repite traducción, cubierta ni prólogo; el resto de papeles sigue ahí.
- Contratos: `tests/test_ficha_datos_edicion.py` (nuevo, sintéticos + render real de una ficha): orden y etiquetas,
  filas vacías fuera, sin sección si no hay filas, ISBN no visible y sí en JSON-LD/meta, «Empieza a leer» solo con
  enlace, botón con afiliado y rel. Ajustados a «(Comprar|Ver) en Amazon»: `test_reading_card_contract.py`,
  `test-reading-amazon-primary-destination-parity.py`, `qa/reading-intake-browser.mjs`; `test_amazon_ficha_completa.py`
  (la traducción ya no está en `amazon_edition_rows`).

## Datos
- Hoy casi todas las fichas solo tendrán la fila «Publicación»: p59 cuenta 0 traductores/ilustradores con fuente.
- `titulo_original`, `titulo_original_anio` y `coleccion` se leen si existen, pero NO están en `BOOK_FIELDS`: no se han
  añadido para no abrir la entrada de datos (el importador de la hoja copia todo campo de `BOOK_FIELDS`). Es trabajo
  de la tarea de datos (p59 o siguiente).
- «Ilustración de cubierta» sale solo de papeles con «cubierta/portada»; un «Ilustrador» genérico sigue en «Más datos».

## Verificaciones (local)
- En verde: test_ficha_datos_edicion (10), test_reading_book_author_country, test_amazon_ficha_completa,
  test_reading_author_page, test_reading_formats y los 4 de «antes de cada push» (131 pasados, 2 omitidos; el único
  fallo, `test_filas_de_la_edicion`, era la aserción de traducción, corregida y repasada).
- `puerta_previa.py --lista`: 147 contratos (>50), la cubre Actions. Los contratos de páginas publicadas
  (card_contract, primary-destination-parity) necesitan el sitio regenerado: los cubre Actions (regenerar-pr).

## Pendiente
- CI de la PR (sin esperar). Fusión de #2743 antes o junto con esta.
- H1: en grupos de títulos repetidos, `book_headings` usa el ISBN como último desempate y puede verse. No se ha tocado.
- Datos de título original, colección e ilustración de cubierta (tarea de datos) y fragmentos oficiales (1 hoy).
