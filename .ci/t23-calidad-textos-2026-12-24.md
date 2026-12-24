# t23 · calidad de los textos propios de las fichas (24-25/12/2026)

## Muestra y método
- Origen: `origin/main` (e15b3d65da8). Libros 28.256 (`data/reading-texts`), autores 2.703, editoriales 60, reseñas 16 (80 párrafos).
- Leídos a mano: 60 fichas al azar de las tocadas en los últimos 3 días (6.300 candidatas, semilla 23), 20 autores y 8 editoriales
  al azar, y las 16 reseñas (primer y último párrafo completos, resto por patrones).
- Conteo sobre el conjunto entero con regex y n-gramas de 6 palabras (`.local/t23/ng.py`, `clases.py`, `impacto.py`; locales, no versionados).
- Límite: no se comprobó contra la sinopsis cada dato (los datos «inventados» solo se ven donde chocan con el propio texto); las
  opiniones de las reseñas viven fuera de git y no se pudieron contrastar.

## Clases de fallo (casos en el conjunto entero) y qué regla las caza
| Clase | Casos | Regla antes | Regla ahora |
|---|---|---|---|
| Habla de la ficha/catálogo («recoge Kindle entre los formatos disponibles», «única edición registrada», «no figuran… en el catálogo») | 4.927 libros (regex ancha: 8.193); 135 autores; 1 sello | META no cubre «ficha/catálogo» | `FICHA_FUENTE` (validate_text, solo nuevo); `SOBRE_LA_WEB` en autores |
| Fecha ISO cruda («2026-09-17») | 7.184 libros | ninguna | `FECHA_ISO` (solo nuevo) |
| «El título lo identifica como el n.º N» | 2.833 libros (6-grama más repetido: 2.010) | `INFERENCIAS['título']` ya existe (solo nuevo) | sin cambio |
| Plantilla «ni audiolibro entre los formatos disponibles» | 3.769 libros (6-grama: 830) | ninguna | cubierta por `FICHA_FUENTE` («entre los formatos disponibles») |
| «se lleva entero en el móvil» | 542 libros | ninguna | `MOVIL_PLANTILLA` (solo nuevo) |
| Concordancia rota «los 422 páginas» | 45 libros | ninguna | `PAGINAS_CONCORDANCIA` en validate_block (también lo guardado: 45 < 500) |
| Título crudo con ruido de colección en el texto («: 18 (Quasar)», «(Campaña…)», «Rituales: 158») | ~8.950 libros; 469 autores (títulos de «por dónde empezar») | ninguna | **no hecho**: nace del dato del catálogo, no del texto; se arregla al pintar/normalizar títulos, no en el validador |
| Anglicismos de género (middle grade, sports romance, dark romance) | 326 libros | ninguna | no hecho: ruido bajo y ambiguo (a veces es el nombre de la colección) |
| Frase cortada al final (sin punto) | 19 libros | longitud/frases ya validan | no hecho (<=19, sin regla fiable) |
| Posible destripe (desenlace, «muere») | 175 libros, 29 autores | ninguna | no hecho: casi todos «deja el desenlace en suspenso»/títulos; revisión manual necesaria |
| Tono de anuncio | 434 libros (casi todo «para regalo»/«ideal para») | `OPINION` ya caza «ideal para» | sin cambio |
| Reseñas: «especialmente» en 15/16 libros (32 párrafos) y «uno de los grandes atractivos de…» (4 libros) | 16 reseñas | `MOLDE` solo cubría 3 aperturas | `MAX_ESPECIALMENTE = 2` + molde «uno de los grandes atractivos» (10 de las 16 guardadas fallarían; se aplica solo a las nuevas) |
| Errores de datos de origen (p. ej. Dalai Lama = 5.º dalái lama «en esta ficha», «Oscar» sin tilde, «Albúm») | 3 vistos | — | no hecho: dato, no texto |

Editoriales: 8 leídas, limpias; no hay clase con >10 casos.

## Cambios (PR de la rama `t23-validador-textos`)
- `scripts/reading-texts.py`: `FICHA_FUENTE`, `FECHA_ISO`, `MOVIL_PLANTILLA` en `validate_text`; `PAGINAS_CONCORDANCIA` en `validate_block`.
- `scripts/reading-author-texts.py`: `SOBRE_LA_WEB` en `_text_errors`.
- `scripts/resenas_lectores.py`: molde + `MAX_ESPECIALMENTE` en `contrato`.
- Pruebas: una por fichero (tests/test_reading_texts.py, test_reading_author_texts.py, test_resenas_lectores.py).

## Impacto sobre lo guardado (`.local/t23/impacto.py`)
- Retirada real al cargar la web: solo `PAGINAS_CONCORDANCIA` (45 bloques, <500). El resto se aplica solo a los textos nuevos
  (libros 10.641 afectados si se aplicara a lo guardado; autores 135; reseñas 10): superaría 500 → no se invalida nada.

## Comprobado
- `pytest tests/test_reading_texts.py tests/test_reading_author_texts.py tests/test_resenas_lectores.py`: pasan (144 con los previos).

## Pendiente / no comprobado
- `tests/test_reading_publisher_texts.py::BuilderTest::test_publisher_page_shows_history…` falla en local por falta de `recomendaciones/index.html` generado (entorno, no mi cambio); lo cubre Actions.
- No se ejecutó `puerta_previa.py` completa si lista >50 contratos (norma 17/12): lo cubre Actions.
- Retirar por fases lo guardado con las reglas nuevas (7.184 fechas ISO, 4.927 «ficha») es decisión aparte; título crudo con ruido de colección (≈8.950) requiere arreglo en normalización de títulos.
- Reescribir con GPT los textos con ficha/ISO ya publicados: no hecho.
