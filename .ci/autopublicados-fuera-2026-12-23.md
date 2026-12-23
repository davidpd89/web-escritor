# Autopublicados fuera de la web (23/12/2026)

Decisión de David (23/12): la web es solo de libros con editorial. Los autopublicados (KDP, Lulu, autor-editor,
sellos de autoedición de pago) no se publican. No hay casilla «Autopublicados».

Rama `feat/autopublicados-fuera`, **apilada sobre #2703** (`feat/sin-portada-fuera`, abierta y roja cuando empecé):
la regla única `portada_provisional.en_la_web` / `enLaWeb` solo existe en esa PR. Esta PR la lleva dentro.

## Cambios
- `scripts/portada_provisional.py` `en_la_web` y `qa/lib/reading-catalogue.mjs` `enLaWeb`: además de publicado y
  con portada real, `autopublicado is not True`. No se borra nada: el libro sigue `publicado` en `data/`, solo no se
  publica. `tests/test_portada_provisional_paridad_js.py` añade casos con `autopublicado`.
- `scripts/build-reading-catalogue.py`: quitada `SELF_PUBLISHED` y su casilla del grupo «Edición» (vuelve a ser
  solo «Ediciones especiales», como antes de #2726). En `assets/reading-catalogue.js` no había texto propio (#2726
  no tocó JS: el JS trata las facetas de forma genérica).
- Entrada: `catalogo_amazon.to_record` rechaza el alta con `reading_autopublicado.motivo` justo después de
  «sin editorial» (`autopublicado: …`, no reintentable, va a descartados). `reading_intake_pipeline` cambia la
  comprobación por subcadena de `SELLOS_DE_PAGO` por el mismo `reading_autopublicado.motivo(record)`.
- `tests/test_book_modified_date_parity.py`: contaba con `estado == 'publicado'`; ahora `en_la_web`. Es el fallo
  que tenía #2703 en Contratos Python (run 51269956538: 2124 subtests «falta HTML»).
- Nuevo contrato `tests/test_autopublicados_fuera_web.py` (sin libros fijos: elige dos con página del catálogo,
  marca uno): ni ficha ni enlace ni `data-book-id` en ninguna salida del builder, ni entrada en el registro de
  contenidos (índice de búsqueda), ni URL en el sitemap (`build-sitemap.collect_urls`), ni casilla en el panel.
- `tests/test_reading_autopublicado.py`: fuera la prueba de la casilla; nuevas pruebas de rechazo en la alta.

## Cifras (data/reading-catalogue.json de origin/main, 23/12)
- Publicados: 28.156. Con `autopublicado: true` en los datos: **0 antes y 0 después** (el campo de #2726 aún no
  se ha materializado: lo pone `repair_autopublicado` en la próxima carga).
- El detector marcaría 2.434 publicados (1.479 plataforma, 778 ISBN 978-84-09, 177 autor como sello); 53 ya
  tienen portada provisional (fuera por #2703). Netos que dejan la web: **2.381**.
- Libros en la web: 28.156 (main) → 26.032 (#2703) → **23.651** tras la próxima carga con esta PR.
  Autopublicados en la web después: **0** (simulado aplicando `marca` a todo el catálogo).

## Verificado en local
- `test_reading_autopublicado`, `test_portada_provisional_paridad_js` (con node), `test_catalogo_amazon`,
  `test_portada_provisional`: 140 passed.
- Tests rápidos de la norma (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 54 passed.

## No verificado en local (lo cubre Actions)
- `tests/test_autopublicados_fuera_web.py`: el render del builder no acabó en 10 min (la máquina tenía 16 python
  y 55 Edge de otras tareas; ni un `ls` de `data/reading-texts` respondía). Lo verifica la CI.
- `puerta_previa.py` lista 159 contratos (>50): no se corre en local.
- `test_reading_catalogue_navigation_ux.py` (solo se quitó `SELF_PUBLISHED` de la tupla).

## Pendiente
- Esta PR incluye #2703. Si #2703 se fusiona antes, actualizar la rama (cambios iguales; sin conflicto esperado).
- Otros tests que cuentan con `estado == 'publicado'` y esperan página (33 ficheros lo usan) pueden salir rojos;
  #2703 ya cambió los que vio. Mirar la CI de esta PR.
- Tras la primera carga con esta PR, comprobar en la web que bajan a ~23.651 fichas y que el sitemap no tiene
  ningún autopublicado.
