# Autopublicados (KDP) y limpieza de otros idiomas — 23/12/2026

Pendiente: «Filtro editorial/autopublicado (KDP sin ISBN) y limpieza de otros idiomas al publicar».
Rama `fix/kdp-idiomas` (worktree `.worktrees/kdp-idiomas`).

## Medidas (catálogo de origin/main 9001254b4db, 28.156 publicados)

Idioma:
- `idioma`: los 28.156 dicen `es`. La alta de Amazon ya rechaza lo que su API marca en otra lengua y lo que no tiene
  idioma y lleva ISBN extranjero (`catalogo_amazon.to_record`).
- Detector actual (`reading_sinopsis_idioma.lengua_de_la_edicion`, sinopsis + título): **0** publicados en otra lengua.
  Sinopsis en otro idioma: 0.
- Agujero: ediciones **sin sinopsis castellana** con título en otra lengua e ISBN de fuera del ámbito hispano. Una
  pasada inicial por palabras del título daba 490 candidatos, casi todos falsos (manga de Pika con título inglés,
  bilingües «X / Y», «Dos caminos», «Il»…). Con la regla final: **7** (6 en inglés y 1 en gallego/portugués):
  «The Reign of Greed», «Finding Freedom…», «Dawn of the Zombie Apocalypse», «Charro Claus and the Tejas Kid»,
  «Case studies OF social responsibility…», «Fandom of our own…», «O desenvolvemento infantil ata os 6 anos».
- El «Idioma» de la ficha de Amazon (`ficha_edicion`) se extraía y no se usaba. No se puede medir sin conexión:
  `data/reading-amazon-audit.json` no guarda la ficha.

Autopublicados (solo publicados, ningún libro sin ISBN: todos los id son `isbn-…`):
- Sello de plataforma (Lulu 914, Independently Published 125, Círculo Rojo 112, Letrame 95, Universo de Letras 83,
  Bubok 56, Palibrio 30, CreateSpace 8, Self Publisher 8…): **1.479**
- ISBN 978-84-09 (autor-editor de la Agencia): **778** (además de los anteriores)
- El autor figura como sello (persona, sin ficha de sello): **177**
- Total `autopublicado: true`: **2.434** (8,6 %)

## Decisión y cambios

A) Idioma (se aparta, no se borra nada):
- `reading_sinopsis_idioma.lengua_sin_sinopsis`: solo decide con un ISBN de fuera del ámbito hispano, sin sinopsis
  castellana y con un título sin rastro del castellano (al menos 2 palabras propias distintas de la otra lengua, ninguna
  castellana, sin ñ/¿/¡ y, para inglés/alemán/francés/italiano, sin á/í/ó/ú). Se conservan lo bilingüe («/ »,
  «Spanish», «bilingüe», «dual»), lo que va entre paréntesis y los sellos de nombre castellano («Ediciones»,
  «Editorial»). Entra en `lengua_de_la_edicion`, así que lo usan `repair_retire_otra_lengua` (borrador, con su ficha
  retirada por `drop_retired_pages`) y el reparador de sinopsis.
- `reading-amazon-audit.apply_ficha_completa`: si la ficha es de esta edición (mismo ISBN-13) y su «Idioma» no es
  castellano, pone `idioma`; la carga siguiente la retira a borrador. `codigo_lengua` traduce el nombre de Amazon.
- Lo dudoso (p. ej. «The Old Man The Sea», una sola palabra propia) sigue publicado.

B) Autopublicado:
- `scripts/reading_autopublicado.py`: detector único (`motivo`) y `marca` (pone o quita `autopublicado: true`).
  Las listas de autoedición, que estaban en dos sitios, salen ahora de aquí (`reading_intake_pipeline.SELF_PUBLISHING`,
  `reading_ttl_source.SELF_PUBLISHED`), con el mismo comportamiento.
- `reading_quarantine.repair_autopublicado` en `REPAIRS` (después de normalizar): cada carga lo calcula en todo el
  catálogo, sin retirar libros ni tocar `fecha_actualizacion`.
- Build: `autopublicado` admitido en `BOOK_FIELDS` (solo `true`). La casilla **«Autopublicados» va dentro del grupo
  «Edición»**, junto a «Ediciones especiales» (`edition_tokens`, recuentos y `data-categories`). El JS ya trata
  cualquier valor nuevo de faceta como categoría: no hay diseño ni JS nuevos. La casilla solo sale cuando algún libro de
  la vista lleva el campo, así que el HTML generado no cambia hasta la primera carga después de fusionar.

## Verificaciones (locales)

- `tests/test_reading_autopublicado.py` (nuevo, 15 tests, todos con libros sintéticos), `test_reading_sinopsis_idioma`,
  `test_reading_facet_counts` (salvo `BuiltHubTests`: el worktree parcial no tiene `recomendaciones/index.html`),
  `test_amazon_ficha_completa`, `test_amazon_edge_ficha`, `test_reading_quarantine`: aprobados (129).
- ANTES DE CADA PUSH: `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`, y además `test_reading_ttl_source` y `test_reading_intake_pipeline`: 100 aprobados.
- `puerta_previa.py --lista`: 291 contratos (más de 50), así que no se ejecutó en local; la cubre Actions.
  `test_reading_catalogue_navigation_ux` (ajustado: `SELF_PUBLISHED` como valor propio) necesita el hub generado:
  lo cubre Actions.

## Pendiente / consultas a David

- **Consulta:** «Autopublicados» enseña SOLO los autopublicados (como «Ediciones especiales»). Si prefieres
  «Ocultar autopublicados» (filtro por exclusión), hace falta lógica nueva en el JS y una decisión de diseño. El campo
  ya está listo para cualquiera de las dos.
- **Consulta:** ¿deben bajar en el orden «Más recientes» o salir de las portadas y colecciones? Hoy solo se marcan.
- «Great Minds» (65 libros de Eureka Math, autor = sello y sin ficha de sello) cae como «el autor figura como sello».
  Se arregla solo si se le crea ficha de sello (`editoriales_desde_libros`) o se decide otra regla.
- Tras la primera carga después de fusionar, comprobar que hay unos 2.434 `autopublicado` y unos 7 libros retirados
  a borrador por idioma.
- No se encontró en `.ci/pendientes/` la fila de este pendiente: el jefe debería marcarla con el número de la PR.
