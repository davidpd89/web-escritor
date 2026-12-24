# QA de 60 fichas de libro en la web publicada (24/12/2026)

## Qué se probó

- 60 fichas `/recomendaciones/libros/<slug>/` de https://davidportodiaz.com, elegidas con la regla `portada_provisional.en_la_web`
  para cubrir: próximos (5), de esta semana (4), antiguos <2015 (4), con/sin Kindle (24/32), audiolibro (15),
  bolsillo (5), tapa dura (19), sin formato con precio (4), saga (8), varios autores (8), título ≥90 caracteres (14),
  sin sinopsis (35), infantil (9), cómic (5), más vendido (1), con/sin valoración (21/39), traductor e ilustrador (3+3).
- 8 formatos: táctil 320, 360 y 390 px; tableta 768 y 1024 (2x); portátil 1366; escritorio 1920; 390 px con el texto
  al 200 % (tamaño de letra raíz x2). 480 cargas con Playwright oculto: un navegador, una pestaña cada vez, cerrado al acabar.
- Por ficha y formato: HTTP, desborde horizontal, migas dentro de pantalla, portada (proporción y resolución real del
  fichero de `srcset`). En 1366: título, autores (y enlace), editorial, fecha, saga, enlaces de Amazon con
  `tag=davidporto-21` y al ASIN de cada formato con precio, precio visible, valoración vigente (≤30 días),
  estado HTTP de todos los enlaces internos (autor, editorial, saga, parecidos) y textos (frases repetidas, cortadas,
  mayúsculas raras). Sin comprar, sin iniciar sesión, sin enviar formularios.

## Resultado

Todo correcto salvo un fallo real de texto:

| Fallo | Clase | Arreglo |
|---|---|---|
| Firmas con los apellidos en mayúsculas: «ZELTIA Asorey IGLESIAS SILVESTRE», «Bonifacio MARTÍN ESCURÍN» ([captura](fichas60-nombre-mayusculas-390.png)) | 79 firmas del catálogo; `clean_author` solo arreglaba las firmas enteras en mayúsculas | `display_author_page` (nueva, `scripts/reading_intake_core.py`; la usa el constructor para libros y fichas de autor) pasa a nombre propio las palabras gritadas de una firma de persona; respeta siglas (MRCS, HOAC), romanos (XIII), entidades y seudónimos de una palabra (SANTIPEREZ). Pruebas en `tests/test_reading_nombres_presentados.py`. No va en `display_author` porque es la grafía canónica de los datos (contrato «una persona por autor»): ahí obligaba a reescribir 28 libros y retirar 10 fichas |

Descartado tras comprobarlo dos veces (no son fallos):

- 3 «404»: libros con portada provisional, fuera de la web a propósito (`en_la_web`, David 22/12). El muestreo ya usa la regla.
- Formatos de los datos sin enlace en la ficha: son los que no tienen precio; el builder no los enlaza a propósito.
- Desborde al 200 %: venía de mi emulación (doblaba el texto dos veces); con la letra raíz x2 no hay desborde en ninguna ficha.
- Frases repetidas o «párrafos sin cierre»: elementos anidados y listas sin espacios en la extracción; el HTML está bien.
- 41 autores sin enlace: no tienen ficha de autor (404, fuera de `data/reading-authors.json`); no hay enlace roto.
- Saga «Mile High» en los datos de «El héroe perdido» (Riordan): dato erróneo, pero la ficha no lo enseña.

## Para David (no se toca)

- Tableta 1024 px a 2x: la portada se pinta a ~248 px CSS y el fichero mayor disponible ronda 330-370 px (44 de 57
  fichas), algo blanda en pantallas retina. Es la resolución de la fuente, no un fallo de código. [Captura](fichas60-portada-1024.jpg)

## Pendiente (datos, no visible en la web)

- 4.906 libros con `categorias_amazon` repetidas en bucle (32 tramos); el builder las deduplica al pintar.
- 55 `descripcion_breve` con «la incluye en para padres» (hueco en la plantilla); no sale en la ficha.
- Tras el despliegue, comprobar en la ficha de «Las tics en el aula de educación infantil» que sale «Zeltia Asorey Iglesias Silvestre».

## Verificación local

- Verdes: `test_reading_nombres_presentados`, `test_reading_intake_core`, `test_reading_institution_authors_smoke`, los 4 de antes de cada push y la puerta del primer commit (19 contratos).
- `test_reading_author_split::test_retired_profiles_point_to_existing_heirs` falla igual sin este cambio (solo lee datos; `consuelo-delgado`). `test_reading_full_synopsis_taxonomy` necesita el HTML generado: lo comprueba la CI.
- La puerta del segundo commit (toca el constructor) pasó de 10 min en local: la cubre Actions.

Scripts de la prueba (locales, no versionados): `qa-artifacts/fichas60/probar.mjs` y el selector de muestra.
