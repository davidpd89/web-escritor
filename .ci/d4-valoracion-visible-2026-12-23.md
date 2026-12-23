# Valoración de Amazon visible (D4, tarea 9, parte visible), 23/12/2026

Origen: `.ci/posicionamiento-d4-2026-12-23.md`, tarea 9; diseño aprobado por David el 23/12 (tablero «Tarea 9»). La
parte de JSON-LD (#2742, p55) ya estaba en main: esta rama parte de `origin/main` 9d89c2c.

## Cambios
- `scripts/build-reading-catalogue.py`:
  - `amazon_ratings_dated()` (última lectura de Amazon por libro con día, nota 1-5, número > 0 y enlace a las
    opiniones) y `amazon_rating_fresh(b)`: solo si el dato tiene `RATING_FRESH_DAYS` = 30 días o menos respecto a
    `--hoy`/día de Madrid (ni viejo, ni sin número, ni sin fecha, ni fechado en el futuro). `amazon_ratings()` no cambia
    (sigue sirviendo para elegir portada de sello).
  - Tarjeta: `stars_line` va justo bajo el autor, «★★★★½ 4,6 (1.497 valoraciones)» (singular «1 valoración»),
    aria-label con «dato del dd/mm/aaaa»; sin dato vigente devuelve `''` (antes pintaba «0 (0)» en todas).
  - Ficha: `amazon_rating_block` tras el botón de compra: nota grande, «de 5 en Amazon», «N valoraciones · dato del
    dd/mm/aaaa» y «Leer las valoraciones en Amazon» (enlace de afiliado guardado por la carga, `#customerReviews`,
    `rel="sponsored nofollow noopener noreferrer"`, `language=es_ES`).
  - Al final de la ficha, `book_faq`/`book_faq_html` (sección «Preguntas frecuentes» con `<details>`, mismo marcado
    que autores y editoriales; las tareas 7/8 pueden añadir preguntas a `book_faq`): «¿Qué opinan los lectores de
    <título>?» → «Tiene una nota media de X sobre 5 en Amazon, con N valoraciones (dato del <fecha>).»
  - Sin FAQPage: el contrato de #2742 prohíbe cualquier cifra de Amazon en el JSON-LD; se deja fuera a propósito.
- `assets/reading-catalogue.css`: estrellas llenas #B99A63; estilos de `.catalogue-amazon-rating`.
- Tests: nuevo `tests/test_valoracion_visible.py` (dato viejo = no sale, 30 días justos sí, sin número/cero/sin
  fecha/futuro/Goodreads = no sale ni en tarjeta ni en ficha ni en la pregunta; bloque junto al botón con enlace
  afiliado y rel; pregunta al final; nada de la nota en el JSON-LD ni en el bloque `if reviews:`).
  `tests/test_reading_card_badges_rating.py` actualizado a la regla nueva (sin línea sin dato vigente).

## Recuento
- Libros con nota de Amazon vigente hoy (≤ 30 días): **0**. Las 1.061 notas de Amazon de
  `assets/reading-market.json` (main y la PR de carga #2689) son del 10 al 15/11/2026. Con este cambio la web deja de
  enseñar estrellas hasta que la carga traiga notas frescas.

## Verificaciones
- `test_valoracion_visible.py` + `test_reading_card_badges_rating.py` + `test_valoracion_externa_fuera_jsonld.py`:
  21 pasan, 1 se salta (sitio sin materializar), 7 subtests.
- Previos al push (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`): 54 pasan.
- `puerta_previa.py --lista`: más de 50 contratos (nombran el builder): la cubre Actions. Contratos locales de
  tarjeta/ficha (27 ficheros que nombran stars_line/render_book/book_card/CSS): lanzados en local, cortados a
  los 20 min sin resultado por la máquina cargada; no comprobados en local, los cubre Actions.
- Regeneración del sitio: por Actions (regenerar-pr), no en local.

## Pendientes
- Carga (plan D4, tarea 9, «listados y autores, ADR 0011»): refrescar `valoracion`/`valoracion_fecha` para que
  `apply_ratings` deje notas de ≤ 30 días; sin eso no se ve ninguna.
- La maqueta (artifact CwRdtbQ1aUMYucaKCcwbvF) no era accesible desde esta sesión: se siguió la especificación
  escrita del encargo. Revisar en QA tras despliegue.
- CI de la PR sin esperar (la sigue el jefe).
