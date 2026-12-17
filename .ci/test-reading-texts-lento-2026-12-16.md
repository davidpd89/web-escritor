# tests/test_reading_texts.py lento (16-17/12/2026)

## Problema
`tests/test_reading_texts.py` agotaba el plazo de 900 s de `run-python-contracts.sh` en runners cargados (PR #2386, rc 124).

## Causa (medida en local, 26.125 libros publicados)
Antes: **871 s** (45 tests, máquina con carga de otros procesos).

| Test | Antes | Causa |
|---|---|---|
| `test_book_page_renders_modules_before_editorial_synopsis` | 698 s | La primera `render_book` con índice activo calcula `related_reciprocal` de los ~26.000 libros (700 s medidos aparte: 1ª ficha 699,6 s, 2ª 0 s), solo para una ficha que no afirma nada sobre relacionados. |
| `test_every_published_book_gets_its_own_reader_module` | 135 s | Recorre todo el catálogo calculando `payload()`, y el 90 % del payload son los afines (~14 ms/libro, cProfile: `_affine_positions`), que el test no usa. |
| `test_publishing_keeps_a_single_own_module...` | 11,6 s | Serializa el catálogo de ~70 MB dos veces. |
| resto | < 5 s cada uno | — |

## Cambios (solo `tests/test_reading_texts.py`; sin tocar plazos, workflows ni flaky-permitidos)
- `sweep()`: un único recorrido de todo el catálogo publicado con `affine_books` sustituido por «sin afines», compartido (caché de clase) por `test_every_published_book...` y `test_families_and_modules...`. Llama al `payload` real, no al memoizado, para no contaminar los tests que sí usan afines. Sigue recorriendo los 26.125 libros.
- `cls.sample`: muestra fija (~400 libros por id) con afines reales, compartida con `test_affines_share_audience...`; `test_families...` la usa para seguir comprobando la familia con `lecturas_afines` incluido.
- `test_book_page_renders...`: `related_reciprocal` sustituido por «sin relacionados» durante los dos renders. El carrusel y el «Si te gusta…» tienen su contrato en `tests/test_reading_related_books.py`; esta prueba comprueba el orden de módulos propios y los enlaces a afines.
- `test_publishing_keeps...`: el catálogo se serializa una vez y se copia (`shutil.copyfile`).

## Tiempos (misma máquina, `python -m pytest tests/test_reading_texts.py --durations`)
| | Antes | Después |
|---|---|---|
| Total | 871 s (14 min 31 s) | **73,5 s** (1 min 13 s) |
| book_page | 698 s | 47,7 s |
| every_published | 135 s | 5,2 s |
| publishing_keeps | 11,6 s | 6,6 s |

Reducción ~12× (muy por debajo de la mitad exigida). 45 tests pasan antes y después (misma cantidad).

## Comprobado
- `tests/test_reading_texts.py`: 45 passed en 73,5 s.
- Puerta previa al push: `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`: 41 passed.

## Pendiente / límites
- El CI no se ha observado: lo sigue el jefe. `book_page` aún tarda ~48 s (pool de relacionados + render sin índice sobre `deepcopy` del catálogo); no hace falta bajarlo más.
- Cobertura que cambia de sitio, no se pierde: los afines reales se prueban en la muestra (~400 libros) y en los tests de afines; los relacionados, en `test_reading_related_books.py`.

Continuar: «Revisa el resultado de la PR de test_reading_texts rápido (rama perf/test-reading-texts-lento) si el jefe lo pide.»
