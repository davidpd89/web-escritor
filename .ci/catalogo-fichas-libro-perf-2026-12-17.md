# Catálogo: fase «fichas de libro» perfilada y optimizada sin cambiar la salida (17/12/2026)

PR #2438 (https://github.com/davidpd89/web-escritor/pull/2438), rama `perf/fichas-libro-2026-12-17`, worktree `.worktrees/fichas-libro-perf` (desde origin/main 914547245a1).
Sigue a `.ci/catalogo-fase-dominante-relacionados-2026-12-16.md` (#2390: build 1540 → 899 s, fichas de libro 415 s).

## Perfil (cProfile, 1 de cada 20 fichas, datos completos del worktree, 26.125 libros)
- Primera ficha 319 s con perfilador: cachés de una vez. `pilot_blocks.pick` 315 s, de ellos ~105 s en la
  deduplicación por shingles (51,5 M evaluaciones del `any()` + el bucle de comunes: las frases fijas del bloque
  «Esta edición en datos» las comparten casi todos los elegidos) y 140 s en `related_reciprocal`.
- `edition_key → work_key → _plain`: 852.000 llamadas para ~26.000 títulos (68 s con perfilador).
- `book_saga`: `next()` sobre la lista de autores en cada llamada.

## Cambios (`scripts/build-reading-catalogue.py`)
1. `pilot_blocks`: filtro por prefijo (Bayardo et al. 2007). Orden fijo de rareza de shingles sacado de los
   PILOT_LIMIT primeros bloques (que se pintan siempre); cada bloque indexa y consulta solo su prefijo
   (`_pilot_prefix`, con un shingle de margen) y el Jaccard se calcula exacto, con la misma división, solo frente a
   los elegidos encontrados. Mismos elegidos y mismo orden.
2. `edition_key`, `adaptation_kind`, `edition_subject`: `functools.lru_cache` (funciones puras del título).
3. `_author_by_name`: diccionario nombre → primer autor (como el `next()`), usado en `book_saga` y en el JSON-LD.
4. Test nuevo `tests/test_reading_pilot_dedup.py`: el filtro elige lo mismo que el algoritmo anterior (8 semillas ×
   3 límites, bloques con frases comunes y casi duplicados). Mutación comprobada: con un prefijo corto falla (13 subtests).

## Medición (arnés: `render_book` de las 26.125 fichas tras preparar el estado de `render_outputs`)
La máquina estaba muy cargada (12 builders de otros trabajadores, 1–2,6 GB libres, paginando): el reloj no es
comparable entre ejecuciones; el tiempo de CPU sí.

| | CPU total | CPU 1.ª ficha (cachés) | CPU resto | reloj |
|---|---:|---:|---:|---:|
| antes (origin/main) | 393,7 s | 108,2 s | 285,5 s | 387,6 s (con poca carga) / 696,7 s |
| después | **260,1 s** | **42,0 s** | **218,1 s** | 283,2 s |

−134 s de CPU (−34 %) en la fase.

## Igualdad de salida
- sha256 de las 26.125 fichas (`render_book`) antes y después: **0 distintas**, sha agregado `cb20d4f04121…`
  idéntico (y también entre dos ejecuciones del original: determinista).
- Puerta rápida de la norma + test nuevo + `test_author_names`: 69 passed.
- `puerta_previa.py -j 4` (219 contratos): 203 ok, 15 sin terminar en 300 s por la carga de la máquina (los cubre
  la CI) y 1 fallo ajeno: `test_night_autorepair` (`tasklist` en cp850 rompe la decodificación UTF-8 en este Windows;
  no toca el builder). En verde lo que roza el cambio: `test_reading_related_books`, `test_reading_pilot_dedup`,
  `test_book_saga_jsonld`, `test_reading_author_page`, `test_book_title_cribado`, `test_author_names`,
  `test_reading_catalogue_determinismo`, `test_reading_catalogue_schema_smoke`. Un primer intento murió sin informe (rc=127).

## Incidencias
- Git muy lento (otros trabajadores): `worktrees.py nuevo` superó 10 min; el `git commit` tardó ~20 min.
- Un proceso externo mató dos veces el arnés cuando su línea de órdenes contenía `build-reading-catalogue.py`
  (rc=1 sin traza); con la copia `_perf_new.py` no pasó. Sin identificar quién.

## Pendiente / ideas
- Ver en CI las líneas `[render_outputs] fichas de libro` cuando la PR salga de borrador.
- Lo que queda por ficha (~8 ms CPU): `related_reason`/`categories` del candidato, `inject_shell`
  (`render_explore` busca la entrada por URL recorriendo todo el registro en cada página: ~1,4 ms) y quizá el GC
  (`gc.freeze()` tras cargar: sin medir). Después, fichas de autor (151 s) y de sello (114 s).
