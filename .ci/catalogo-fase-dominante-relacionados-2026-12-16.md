# Catálogo: fase dominante medida en local y optimizada (16/12/2026)

PR #2390, rama `jefe18/catalogo-check-rapido`, worktree `C:\GIT\we-wt-ci-rapido`.

## Medición local (instrumentación de 63537d50ad7, datos completos del worktree, 26.125 libros publicados)
Antes (`python scripts/build-reading-catalogue.py --check`, total 1540,5 s):
- **fichas de libro (26125): 941,5 s** ← dominante
- fichas de autor 187,2 s · fichas de sello 162,5 s · índice de autores 62,0 s · hubs 45,2 s · cargar 44,9 s · créditos 44,7 s · resto < 21 s
- Perfil (cProfile, 200 fichas): casi todo en `pilot_blocks → isbn_facts_block → related_reciprocal → _related_base`.
  `similar_authors` no era la fase dominante.

Después (mismo comando y datos, commit 40fafa807ad): **total 899,3 s** (−641 s).
- fichas de libro 414,9 s (antes 941,5) — sigue siendo la mayor; fichas de autor 150,6 · fichas de sello 114,3 ·
  cargar 57,1 · hubs 42,6 · índice de autores 37,0 · créditos 33,4 · resto < 25 s. Tiempos locales con carga variable.

## Cambios (commit 40fafa807ad)
1. `_related_shared_head`: la puntuación de un candidato ajeno y el filtro de público/edad solo dependen de
   (categorías buscadas, público, edad mínima); 26.125 libros comparten 1.996 claves. Se calcula una vez por clave
   (64 primeras filas); los del mismo autor se puntúan aparte con las mismas sumas en el mismo orden (sin `sum()`,
   que en 3.12 compensa). Si las filas no bastan, cálculo de siempre (`_related_head`).
2. `related_pool` devolvía en la primera llamada una copia local y no `_RELATED_POOL`: `pool['final']` se perdía y
   `related_reciprocal` se calculaba dos veces por build (52.250 llamadas para 26.125 libros en el perfil).

## Verificaciones
- Igualdad completa frente a HEAD (módulo original cargado aparte): sha256 de base + afines + finales de los 26.125
  libros idéntico (`5249ad46…`). `related_reciprocal`: 287 s → 50–71 s.
- `render_outputs` sobre la muestra de `tests/reading_muestra.py` (1.129 libros, 1.834 archivos): sha256 idéntico
  original/nuevo (`ce76b2a6…`).
- `tests/test_reading_related_books.py`: 13 passed (incluye el test nuevo de igualdad de hash, 1 de cada 40 libros).
- Puerta rápida de la norma (reparar_en_origen, cobertura, gh_listas): 41 passed.

## Notas
- El `--check` local acaba en «Catálogo desactualizado» (también antes del cambio): los datos del worktree van por
  delante de los generados en disco; no es de este cambio.
- Main: último «Contratos en main tras fusionar» completado en success; el de 16073f3290 estaba en cola.

## Pendiente
- Ver en CI las líneas `[render_outputs]` del job del catálogo cuando la PR salga de borrador.
- Si hace falta más: perfilar lo que queda en fichas de libro (415 s; en el perfil, `edition_key`/`work_key` y el
  bucle de `pilot_blocks`), luego fichas de autor (151 s) y de sello (114 s).
