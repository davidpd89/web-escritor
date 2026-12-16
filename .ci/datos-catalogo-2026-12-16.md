# Calidad de datos del catálogo (jefe 16/12)

Tarea agrupada: PENDIENTES 15 (samuel74), 103 (sellos finos) y 104 (orden de claves). Base: origin/main 26bf3b4.

## 103 · Sellos con 1-2 libros → noindex,follow y fuera del sitemap: HECHO
- #2306 fusionada (16/12 02:46). `publisher_is_thin` en scripts/build-reading-catalogue.py.
- Comprobado en producción (16/12): sitemap-editoriales.xml tiene 845 fichas de sello; de los 20 sellos con ≤2 libros
  publicados, 19 están fuera del sitemap y con `noindex,follow` (muestra: ediciones-vestigio, los-libros-del-lince,
  dolmen-editorial). El restante (edhasa) es indexable por regla: tiene «Próximos lanzamientos».

## 104 · Orden de claves de libro-categorias.json: EN CURSO EN OTRA PR
- #2375 (lista, auto-merge activo) hace la forma canónica única en reading_catalogue_store. No se duplica.

## 15 · samuel74
### Grafías apellido-nombre: ARREGLADO EN ORIGEN (esta PR)
- Causa: la fuente vuelca «Apellido, Nombre» sin la coma («Doyle Arthur Conan», «Banfi Cristina», «Darío Rubén»);
  `unify_spellings` solo unía variantes de tildes/mayúsculas/signos (clave `_fold`, sensible al orden).
- Arreglo: `rotation_key` + `_unify_rotations` en scripts/reading_intake_core.py dentro de `unify_spellings`, el
  detector que comparten el reparador (normalize-reading-authors.py, que la carga nocturna ejecuta en
  refresh-reading-catalogue.py) y el contrato (`test_published_catalogue_has_one_spelling_per_person`).
  Solo rotaciones de 2-3 palabras distintas de personas; no toca «García Martín»/«Martín García» (puede ser otra
  persona), «Asato Asato», entidades ni colectivas. Orden: ficha escrita a mano; si no, la que empieza por nombre de
  pila según el propio catálogo («Cristina» abre 120 firmas, «Banfi» 1); en empate, `_spelling_rank`.
- El normalizador cambia también la firma en `descripcion_breve` (antes quedaba «…, de Lim Lina»).
- Datos (salida del normalizador, no a mano): 11 libros; fichas nuevas Cristina Banfi, Rubén Darío, Juana Castro,
  Aya Koda, Taro Bonten, Asato Shima, Lallemand Orianne; retiradas con heredera Banfi Cristina y Darío Rubén.
- Queda a propósito: 5 pares que no son rotación (García Martín/Martín García, Hernández López/López Hernández…),
  y «Lallemand Orianne» gana a «Orianne LALLEMAND» por empate (la mayúscula pesa): sin dato para elegir mejor.

### Sinopsis idénticas (16 grupos): PENDIENTE ACOTADO
- 14 son ediciones/series del mismo autor (legítimas). Solo 2 cruzan obras: «La nobleza de las flores 21» lleva la
  de «Hirayasumi 10» (Milky Way, 9791388495380) y «Old knight, new post» la de «Persona 5 vol. 2» (Babylon,
  9791387593391). Necesita una regla de lote (misma sinopsis larga en libros de autores disjuntos → retirar la
  sinopsis del que no es su dueño o de ambos) en REGLAS_DE_LOTE de reparar_en_origen. Sesión aparte.

### Regenerar 21 fichas tras #2326: HECHO (Actions)
- Producción 16/12: herederas eugene-sue, jose-maria-vargas-vila y juan-diaz-canales en 200; las 3 retiradas dan
  404 (página borrada y baja anotada en reading-author-retirements.json, que acepta el control de enlaces).

## Verificación local
- Puerta: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas + test_reading_author_split,
  test_author_names, test_catalogo_amazon: 188 pasan; falla solo `test_retired_profiles_point_to_existing_heirs`
  (exige páginas generadas; el worktree ligero no las tiene; mismo fallo en main con armando-bastida).
- Tests de ingesta y autores (12 ficheros): 184 pasan. `normalize-reading-authors.py --check`: limpio.
- Test nuevo `test_surname_first_rotation_unifies_towards_given_name_first` falla en main (no hay unificación) y
  pasa aquí; `test_description_follows_the_unified_spelling` igual.
- check-reading-data.py no es ejecutable en el worktree ligero (portadas y páginas generadas): lo da la CI.
