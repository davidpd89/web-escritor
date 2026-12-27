# Atlas literario por ciudades (n20 → n23) — 26-27/12/2026

PR: https://github.com/davidpd89/web-escritor/pull/3270 (rama `samuel/atlas-ciudades`, **NO FUSIONAR**: en revisión de David).
Worktree: `C:/GIT/web-escritor/.worktrees/samuel-atlas`.

## n20 (26/12)
- `scripts/atlas_ciudades.py`: fases `wikidata`, `lugares`, `libros`, `construir` → `data/atlas/ciudades*.json`.
- Índice del Atlas por ciudades y una página por ciudad (`atlas-literario/<ciudad>/`), cada relación con su fuente.
- n20 se paró sin commit; su árbol se confirmó en `21c2695a7cb` y se abrió la PR #3270.

## Correcciones n22 (27/12)
Commits: `9e6458a1ff6` (datos y forma), `8d41cfe75fc` (libros retirados), más la unión de `origin/main`.

| # | Antes (n20, 01:25) | Después (n22) |
|---|---|---|
| 1 Ciudades españolas | Tipo Q2074737 (municipio de España) no colgaba de Q486972: Sevilla, Oviedo, Santiago… marcadas «asentamiento: false». | Asentamiento por clase: también municipio (subclase de Q15284) que no sea país ni región. `tests/test_atlas_ciudades_clases.py` (Sevilla Q2074737 sí, Barcelona Q515 sí, país no). Entran Valencia, Zaragoza, Vigo, Salamanca, Valladolid, Granada, Bilbao, Oviedo, San Sebastián, León, Pamplona, Santiago, Córdoba, Cartagena, Toledo, Santander. Monterrey no llega ni al umbral de datos. |
| 2 Barrios | Hampstead como ciudad aparte; dos «Tokio». | Hampstead dentro de Londres; Manhattan/Brooklyn/Queens van a Nueva York; una sola Tokio. |
| 3 Lugares repetidos | 46 repetidos (Barcelona: 4× La Rambla, 3× «Templo Expiatorio de la Sagrada Familia»). | 0. Un lugar = una entrada con sus libros y autores; nombre común («Sagrada Familia: 3 libros»). |
| 4 Orden de autores | Por recuento de libros antiguos: Barcelona empezaba por César Mallorquí, Artur Laperla, Albert Espinosa. | Por demanda (ventas y títulos en Amazon): Vargas Llosa, Ruiz Zafón, Mendoza, Falcones, Matute, Marsé… Zafón y Mendoza no salían porque solo contaba libros antiguos. |
| 5 Títulos | «La Sombra del Viento: 1 (Carlos Ruiz Zafón)», dos ediciones de la misma obra. | `display_title`: «La sombra del viento», «Marina», una edición por obra. |
| 6 Homónimas | «Cambridge», «Portland» sin distinguir. | Cambridge (Reino Unido) / Cambridge (Estados Unidos), Portland (Oregón) / Portland (Maine). |
| 7 Mínimo útil | 112 ciudades con página, algunas con 3 autores y sin libros (Forlì, Peoria, Torrelavega, Tucson). | Página solo con 5 autores y 5 libros, o 5 autores y 4 lugares: **22 de 148** con página (Madrid, Barcelona, Nueva York, Londres, París, Ciudad de México, Buenos Aires, Sevilla, Roma, Tokio, Boston, Berlín, Viena, San Francisco, Nápoles, Dublín, Estocolmo, Oxford, Bruselas, Edimburgo, Praga, Lisboa). Las otras 126 guardan sus datos en `ciudades.json` (`publicada: false`). Nació / vivió / murió / ambientado se distinguen en cada autor y libro. |
| 8 Desborde | Captura de Madrid 13.088 px de ancho; Barcelona 6.368. | `scrollWidth` = ancho de ventana a 390 y 1366 en Barcelona, Sevilla e índice (medido hoy). `tests/test_atlas_desborde.py` lo vigila (índice, Madrid, Barcelona, Sevilla). |
| 9 Ficha de ciudad | Texto largo de dos pantallas con hueco a la izquierda. | Estructura de #3268: abanico de 3 portadas, nombre y recuentos con párrafo concreto, «Empieza por este libro» con Amazon; pestañas Libros, Autores, Lugares, La ciudad, Preguntas. Sant Jordi, Qué sabemos, Antes de ir y Fuentes, plegados en «La ciudad». |
| 10 H1 y título | «Barcelona: Ciudad de la Literatura y Sant Jordi». | «Barcelona en los libros: novelas, autores y lugares». |
| 11 Lugares | Lista de líneas con «Fuente». | Tarjetas con portadas pequeñas y enlaces; fuentes en un desplegable al final. |
| 12 Fuentes | «Fuente»/«Wikidata» en cada autor y libro. | Un desplegable «De dónde salen estos datos» por sección. |
| 13 Índice | Media pantalla vacía; tarjeta gris con línea dorada; Nueva York con «Un hombre de honor» dos veces. | Cabecera compacta como el catálogo; tarjeta blanca; tres portadas distintas; autores nombrados por demanda. |

Arreglo extra (27/12, esta sesión): `build-atlas-pages.py` ya no enlaza libros que han dejado de estar en la web (Madrid enlazaba un sudoku retirado y el contrato de publicación fallaba con «libro sin HTML»).

## Verificaciones
- `build-atlas-pages.py --check`: PASS (22 ciudades, 18 fichas y hub, al día tras unir main).
- `check_atlas_release_contract.py`: 0 errores.
- Contratos de la puerta, fichero a fichero: atlas_ciudades_clases, atlas_desborde, atlas_directory_allowed, atlas_independiente, atlas_place_authors, check_js_lint_qa, check_reading_data_cobertura, css_has_raiz, gh_listas, git_rutas_nul, gpt_modo, reparar_en_origen, reparto_workers, salida_qa_js, un_solo_azul, atlas-wikidata-feed: verdes.
- Las 35 páginas de `atlas-literario/` tienen exactamente un H1.
- Capturas (Playwright, portadas servidas desde el almacén como en producción): `C:/GIT/web-escritor/.ci/capturas-atlas/{barcelona,sevilla,indice}-{movil,escritorio}[-completa].png`.

## Fallos y avisos
- `test-atlas-pages.py::test_atlas_is_in_registry_navigation_and_public_namespace`: necesita `sitemap.xml`, que es generado y no está en git (falla igual en cualquier worktree). Lo cubre Actions.
- `puerta_previa.py` en Git Bash mata el shell sin salida: es lo que dejó parada la sesión anterior. Causa: `test-publish-qa-refresh.py` lanza `materializar_generados.py --asegurar` (el catálogo entero; prohibido en local). `test_carga_escribe_solo_lo_publicable.py` y `test_titulos_un_solo_h1.py` (recorre todo el árbol publicado) se colgaron en local: delegados a Actions. Merece fila en `.ci/pendientes/actions/`: la puerta debería excluir los contratos que materializan el catálogo.
- En local las portadas no se ven (`/assets/reading-covers/…` se reescribe al almacén en `build-public-dist.py`); en producción sí.

## Pendiente (n22)
- Revisión de David de la PR #3270 (sigue sin fusionar).
- Que Actions confirme los contratos delegados.

## Remate n23 (27/12, 04:45-06:30)
Unida `origin/main` (#3282, guarda de construcción entera). La forma de las páginas no cambia.

| # | Antes (capturas 03:22) | Después (n23) |
|---|---|---|
| 1 Autores sin foto | Círculo gris vacío (`atlas-face--empty`): 10 de 20 en Sevilla, 52 de 96 en Barcelona. | Sus iniciales en el círculo (azul, borde dorado), igual que la ficha de autor de la web (`author_photo` → `catalogue-author-photo--initials`, también en #3268). 0 círculos vacíos en las 4 páginas capturadas. |
| 2 Hueco blanco en Lugares | Camp Nou y Park Güell (y 16 libros más) con hueco: `ciudades.json` guardaba la ruta antigua de la portada y la carga la versiona al cambiarla (`isbn-…-v87d14a95.webp`): 18 de 533 rutas viejas. | `build-atlas-pages.py` toma portada, ancho y alto del catálogo actual en cada construcción (y quita los libros que ya no están en la web). 0 imágenes rotas en las capturas. Sin portada no se pinta nada. |
| 3 Salto en móvil | Todas las tarjetas medían lo que la del título más largo (356 px frente a 304) + 12 px: ~64 px en blanco antes de «Los enlaces de Amazon son de afiliado». | Título en 2 líneas como mucho, autor en 1 y nota a .4rem: ~23 px (medido a 390 px en Sevilla, Barcelona y Granada). |
| 4-5 Pocas ciudades | 22 páginas. Valencia 20 autores/0 libros, Zaragoza 19/0, Granada 10/1, Bilbao 8/1, Buenos Aires 37/6, Ciudad de México 41/5. 423 coincidencias de libros. | **26 páginas** (entran Granada 9 libros, Córdoba 6, Toledo 5, Chicago 6; no sale ninguna). Valencia 3, Zaragoza 2, Bilbao 2 (siguen sin página: mínimo de 5 libros intacto), Buenos Aires 9, Ciudad de México 6, Sevilla 22, Barcelona 53. 612 coincidencias. |
| 6 Contratos de lo tocado | Rojo por `test_guia_selectores_vivos`: la guía buscaba `#atlas-search-form`, que el índice nuevo ya no tiene. | El paso apunta a `.catalogue-search-area` («Busca una ciudad») y el siguiente habla de ciudades: formato cambiado a propósito, paso actualizado, no borrado. 0 selectores muertos en la zona atlas. Los demás rojos del log los marca la propia puerta como «ya fallan en origin/main» o «leen lo generado». |

### Reglas de ambientación (punto 4): medición a mano
Se aprueba una regla con 38 de 40 (95 %) o más; con menos de 40 casos se leen todos. Semilla 77 salvo donde se dice.
- (a) Géneros y materias de Amazon que nombren la ciudad: **0 candidatos**; `categorias_amazon` solo llega a país (México, 62 libros de historia). No hay regla que medir.
- (b) `titulo_en` (ciudad en el título de una obra de ficción: «en/a/sobre {C}», «{C}, 1714», «La {C} de…», título = ciudad; la sinopsis tiene que nombrarla y ser la primera ciudad que nombra; fuera guías, planos, ensayo, historia, poesía; solo ciudades con 5 autores o más): **26/27 → aprobada** (falla «Manuscrito encontrado en Zaragoza»). Versiones previas descartadas: nombre suelto en cualquier título 22/40 (Lorca, Darwin, Batman); solo ficción 36/40 y 37/40 (semillas 23 y 2312); sin pedir la sinopsis 36/40.
- (b) `titulo_de` («Los ladrones de Londres»): **26/31 → rechazada** (origen del personaje: «doña Catalina de Oviedo», «El hombre de Londres», «Viaje de Londres a Génova»).
- (c) `ambiguas`: Valencia, Granada, Córdoba y Toledo (antes nunca se buscaban) solo con una regla de contexto ya aprobada y sin Venezuela/Nicaragua/Argentina/Ohio en la sinopsis: **36/36 → aprobada**.
- (c) `corazon_de` («en el corazón / las afueras / un barrio / un piso / un hotel / el puerto de {C}»): **19/20 → aprobada** (falla «desde las afueras de Moscú hasta Berlín»).
- (c) `en_la_adj` («en la Granada nazarí», «la Barcelona modernista»): **18/20 → rechazada** (Virgilio «en la Roma imperial»).
- (c) `recorre` («deambula por las calles de»): **8/9 → rechazada** («la guía recorre Londres»).
- (c) `escenario` («con {C} como escenario»): 0 casos.
- Fallo de clase, no regla: Zaragoza salía «homónima de sí misma» (dos entidades de Wikidata con otro país en la caché); ahora se resuelve cada entidad a su ciudad antes de comparar. Alias de Ciudad de México (CDMX, México D. F.): 0 apariciones.

### Verificaciones n23
- `build-atlas-pages.py --check`: PASS (26 ciudades, 18 fichas y hub). `check_atlas_release_contract.py`: 0 errores.
- pytest local: `tests/test_atlas_*.py` (menos `integration_real_catalogue`, que lee fichas generadas), atlas-wikidata-feed, author_atlas_places, zone_atlas_published_link_closure, css_has_raiz, un_solo_azul, check_js_lint_qa, salida_qa_js y los cinco de ANTES DE CADA PUSH: 290 verdes. `test_atlas_retira_fichas_obsoletas` dio PermissionError del `tmp_path` de este PC; con `--basetemp` propio, verde.
- Nuevo `tests/test_atlas_remate_n23.py` (8): iniciales, portada del catálogo actual, reglas de título y ambiguas, aprobación al 95 %.
- Guía: zona atlas sin selectores muertos contra la página estática (la prueba completa construye una muestra del catálogo: la cubre Actions).
- Capturas (Playwright, servidor `qa_static_server.py` con portadas del almacén): `C:/GIT/web-escritor/.ci/capturas-atlas/{barcelona,sevilla,granada,indice}-{movil,escritorio}-n23[-completa].png` y `barcelona-*-n23-lugares.png`. `scrollWidth` = ancho de la ventana en las 8.
- `puerta_previa.py`: más de 50 contratos → no se ejecuta en local; la cubre Actions.

### Pendiente
- Que Actions confirme los contratos delegados en la PR #3270. **NO FUSIONAR**: decide David.
- Valencia, Zaragoza y Bilbao siguen sin página: faltan libros con la ciudad nombrada con precisión en sinopsis o título.
- Fila nueva de CI: `.ci/pendientes/actions/2026-12-27-guia-de-la-web-un-cambio-de-marcado-del.md`.
