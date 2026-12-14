# Fichas de libro y agrupación por autor — 14/12/2026

## Hecho
- `scripts/author_names.py`: identidad de autor única (`author_key`: sin tildes/signos/espacios y «Apellidos, Nombre» en orden),
  `is_collective`/`may_have_card`, `preferred_name`, `canonical_map` y `work_key` (clave de obra).
- Carga (`reading_intake_core`: `author_index`/`canonical_authors`/`split_authors`, también «&» y «and»), altas
  (`reading_intake_pipeline.alta_autores`: una ficha por persona con ≥2 libros, sumando variantes de grafía),
  priorizador y aviso de «autor pendiente» de `catalogo_amazon.py` (antes `normalize_text` y nombre exacto),
  builder (`edition_key` delega en `work_key`; nuevas marcas de edición: «Ediciones icónicas», «con prólogo de…», «basado en la obra de…»),
  registro de obras (`reading-works.py` agrupa por persona, no por grafía) y `normalize-reading-authors.py` (unifica grafías con o sin ficha).
- Datos: 139 libros con la grafía unificada, 101 fichas bibliográficas nuevas (autores con ≥2 libros, sin biografía inventada),
  6 fichas huérfanas/duplicadas retiradas con su baja anotada (Hyuganatsu → Hyūga Natsu, «Vv.aa. Vv.aa.»/«Vvaa Vvaa» → Varios autores,
  3 huérfanas sin libros), registro de obras al día (+7 obras, 32 cambios).
- `scripts/medir-fichas-autor.py` (medición reproducible) y `scripts/comprobar-fichas-autor-produccion.py` (comprobación en producción).
- Tests: `tests/test_author_names.py` (clave, grafía preferida, altas por persona, ediciones, contrato sobre datos reales).

## Cifras (antes → después, libros publicados 25.127)
| medida | antes | después |
|---|---|---|
| personas con varias firmas | 113 | 0 |
| pares de fichas de la misma persona | 2 | 0 |
| fichas de autor | 3.656 | 3.750 |
| autores con ≥2 libros y persona sin ficha | 101 | 0 |
| libros con algún autor sin ficha | 14.501 | 14.347 (son los autores de 1 libro: por regla no tienen ficha) |
| autores ≥3 libros sin ficha | 17 | 15 (entidades: Iberley, Lefebvre, RBA Coleccionables…; por regla sin ficha) |
| firmas colectivas con ficha propia | 3 | 1 |
| libros sin autor | 0 | 0 |
`pendientes-creacion.json` vive en la rama `catalogo-estado` (no en main): 0 coincidencias medibles aquí; la regla de altas es la misma para esos autores.

## Producción (UA de navegador, 14/12)
10 fichas con más libros (Ernesto Valdés Jane 57, Eme Moragues 53, Beatriz Coronado 35, Jane Austen 34, García Lorca 34,
Elsa Rubio Duce 33, M.ª del Carmen Bengoechea 31, Flor de Espino 29, George Orwell 28, Brian Tracy 26): 10/10 listan el 100 % de sus
libros del catálogo y 6 libros de muestra por autor enlazan de vuelta a la ficha (0 fallos). Las 101 fichas nuevas aún no están publicadas (salen en el siguiente despliegue).

## Fallos y causas
- Clase de fallo: cada sitio comparaba autores a su manera (`_fold`, `normalize_text`, nombre exacto) → duplicados de ficha, libros sin enlace, ediciones sin agrupar.
- `normalize-reading-authors.py` creaba ficha a todo autor de un libro cambiado aunque tuviera un solo libro (+93 fichas): ahora solo las herederas de una ficha retirada.
- CI de la PR (content-indexes/paginas): `isbn-9788419356871 obra duplicada` — unificar «Ms.»/«M.s.» Garcia Gomez de las Heras dejaba dos ISBN de la misma obra con título y autores iguales y el validador exige reunirlos. Causa raíz: la unificación no respetaba esa unicidad. Arreglo: `normalize-reading-authors.plan` no unifica un libro si crea esa colisión (el par queda para reunir) + test `test_unificar_no_crea_obras_duplicadas`. Validado con `reading_quarantine.py` (validate) en local.
- Pruebas que no pueden correr en el checkout parcial (faltan páginas generadas y `.github`): test_published_book_author_parity, test_retired_profiles_point_to_existing_heirs, test_main_lo_llama_y_el_workflow…, test_the_link_check…: se comprueban en CI.

## Pendiente
- Edge 9270 (SiteStripe Audible/Kindle Unlimited): no responde en 127.0.0.1:9270 y `.ci/amazon-afiliados-enlaces-2026-12-14.md` no está en origin/main (lo lleva otra rama); sin anotar.
- Autores de 1 libro (14.347 libros) sin ficha: decisión de producto (regla ≥2 libros), no tocada.
- Obras con subtítulo distinto («Dracula» / «Dracula 65») no se agrupan por prudencia (volúmenes de manga).

## Continuar en un chat nuevo
«Lee .ci/portodiaz-fichas-2026-12-14.md; comprueba que la PR de fichas por autor se fusionó y que las fichas nuevas están en producción con scripts/comprobar-fichas-autor-produccion.py.»

## Actualización (rebase sobre #2264)
Mientras esperaba la CI, #2264 (otra sesión) fusionó la unificación de grafías de los datos (113 → 1 persona con varias firmas, 3.780 fichas).
Esta PR queda reducida a lo complementario: clave común `author_key` («Apellidos, Nombre», colectivos repetidos «Vv.aa. Vv.aa.»,
«&»/«and» entre coautores) en carga, altas por persona, priorizador y pendientes de `catalogo_amazon`, `edition_key` compartida con
marcas nuevas, registro de obras por persona, guarda de obras duplicadas en el primer bucle del normalizador y los scripts de medición/producción.
Datos: 2 libros normalizados (coautores con «&», «Anónimo Anónimo»), +3 fichas, registro de obras +5 obras/26 cambios.
Las cifras de arriba (101 fichas, 139 libros) eran de la primera versión; las de #2264 las sustituyen.
La CI anterior falló por 3 causas ya corregidas (obra duplicada isbn-9788419356871, FUENTES de materializar, contratos de datos sin registrar).
