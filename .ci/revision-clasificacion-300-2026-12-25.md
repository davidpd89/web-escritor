# Revisión de clasificación: 300 libros con salida del 25/11/2026 al 28/02/2027 (25/12/2026)

Rama `clasif-muestra-300`, worktree `C:/GIT/we-clasif-muestra` (desde origin/main 4bf7dba2f09). Sin navegador ni GPT:
he juzgado yo cada ficha con título, autor, sello y sinopsis.

## Muestra
`python scripts/muestra_clasificacion.py --salida X.jsonl` (semilla 1225): de los 5.067 publicados en el rango, 300
estratificados por el primer género (34 estratos). Por libro: géneros propios, tipo de libro (`book_group`), público y
rutas de Amazon tal como las pinta el catálogo (barrido + migas + equivalencias + infantil). `--todo` vuelca el
catálogo entero (29.768 publicados), sin sinopsis, para medir antes y después.

## Acierto por campo (antes del arreglo)
| Campo | Fallos | Acierto |
|---|---|---|
| Género propio | 5 | 98,3 % |
| Público (infantil / juvenil / adulto) | 1 | 99,7 % |
| Tipo de libro (casilla de arriba) | 12 | 96,0 % |
| Ruta de Amazon que mostramos | 10 | 96,7 % |

Con los dos arreglos de abajo, en la muestra: género 99,0 % (135 y 150 pasan a Teatro), tipo de libro 97,7 % (51, 65,
242; 135 y 150 pasan a «Poesía y teatro»).

## Clases de fallo y causa
| Clase | Muestra | Catálogo | Causa | Qué se hace |
|---|---|---|---|---|
| Salud y bienestar en «Cocina y alimentación» (yin yoga, longevidad con ejercicios, aromaterapia, piel, inmunidad) | 5 | 399 en Cocina sin género cocina | `nutricion-y-bienestar` está en el grupo Cocina y va antes que Crecimiento | **Arreglado** (regla clara, ver abajo) |
| Teatro del Siglo de Oro como Historia (Linkgua, «… (Teatro)») | 2 | 66 | materia de Amazon «Universitarios > Humanidades > Historia» → género historia | **Arreglado** |
| Novela con solo rutas de no ficción (novela histórica en «Historia y ensayo > Historia») | 2 | 178 | el propio Amazon (barrido o migas), no heredada | Pendiente: haría falta sumar la ruta de su género, como `aplicar_infantil` |
| Novela romántica adulta solo en Juvenil de Amazon (Faeris, Tubolsillo) | 2 | sin medir | el propio Amazon | No se toca: es su árbol |
| Rutas basura de otra edición (Ana Karenina en Idiomas, Teatro ruso y ELE; examen ROAC en «Crítica literaria > Referencia») | 2 | sin medir | ASIN compartidos en el barrido | Pendiente: mirar el casado por ASIN |
| Economía/manuales se lleva libros de historia («La guerra del tequila», «La catedral de aire») | 3 | sin medir | `manuales` va antes que `historia` en BOOK_GROUPS | No se toca: hay ensayos económicos que sí son de ahí |
| Heredada demasiado amplia («Estudio y trabajo > Universitarios») | 1 | sin medir | equivalencia de género | Pendiente |
| Sueltos: oraciones como autoayuda, exégesis bíblica como historia, cuento infantil de 42 págs. sin «infantil» | 3 | — | materias del sello | Sin regla clara |

Otro hallazgo fuera de la clasificación: «Entre el olor de las páginas» (Letrame) publica como sinopsis «PENTIENTE DE
SINOPSIS … gsagarghrgh…». Es un texto de relleno del sello; habría que vetar sinopsis así en `reparar_en_origen`.

## Arreglos en origen
1. `build-reading-catalogue.py` → `book_group`: «Nutrición y bienestar» sin cocina ya no lleva a Cocina un libro de
   autoayuda o crianza, psicología, religión u ocio (este último solo con el género `ocio-y-aficiones`) si el título no
   habla de comida (`FOOD_TITLE`: alimentación, dieta, recetas, ayuno, microbiota, glucosa…). Solo bienestar,
   bienestar + divulgación o un tema de ocio suelto siguen en Cocina: no se adivina.
   Catálogo entero: **81 libros** cambian de tipo (59 → Crecimiento, 9 → Religión, 7 → Psicología, 6 → Ocio); ningún
   otro campo cambia.
2. `reading_taxonomy.py` → `repair_theatre_collection` (en `repair_classification`, antes de los veredictos): un título
   con la colección «(Teatro)» recibe el género Teatro y pierde la historia y el ensayo de la materia, salvo que el
   título hable de historia; los libros con veredicto no se tocan. Catálogo entero: **66 libros** (36 historia →
   teatro, 13 historia + ensayo → teatro, 2 ensayo → teatro, 15 solo suman teatro). Segunda pasada: no cambia nada.

20 cambios al azar de cada regla (semilla 2512): los 20 de Teatro son obras de teatro de Linkgua; de los 20 de
bienestar, ninguno queda peor que en Cocina (p. ej. «Mamayoga» → Crecimiento, «Raja Yoga» → Religión, «Sin cadena
hasta la meta» (ciclismo) → Ocio). El más dudoso: «Diagnóstico, terapia manual y dolor» → Crecimiento.

## Datos
**No se han tocado los datos de `data/reading-catalogue`**: hay una carga publicando. La regla de Teatro la aplica la
carga (`reading_quarantine.apply` → `repair_classification`); la de Cocina se aplica sola al construir.

## Verificaciones
- `tests/test_clasificacion_revision_300.py` (nueva, 5 pruebas): en verde.
- Pruebas de taxonomía y clasificación (test_reading_taxonomy, classification_repair, category_invariants,
  classification_semantics, verdicts, taxonomy_children/derived, title_only_fiction, genero_departamentos) y las de
  antes de cada push: en verde.
- `puerta_previa.py` (16 contratos): fallan test-ics-required-event-fields, test-reading-card-title-integrity y
  test-reading-catalogue (leen lo generado, que en local va por detrás: los cubre la CI) y
  test-reading-amazon-primary-destination-parity y `test_reading_facet_counts::test_built_hub_has_every_facet_counted`,
  que **fallan igual sin el cambio** (comprobado con stash).
- Contratos en main: último run completado en verde (04:52 UTC).

## Pendientes
- Ruta de ficción para novelas que Amazon pone solo en no ficción (178).
- Casado por ASIN que trae rutas de otra edición.
- Sinopsis de relleno («PENTIENTE DE SINOPSIS»).
