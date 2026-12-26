# Autores pendientes por lotes SPARQL (26/12/2026)

Rama `perf/autores-sparql-lotes` (worktree `.worktrees/autores-lotes`).

## Problema medido
- Run 51832251393 («Autores pendientes», 26/12): 104 de 24.586 pendientes en 34 min (cortado además por una carga en espera).
- Medición en local del método de uno en uno (`search` + `entities`, 30 autores nuevos): 12,8 s/autor, 2,6 peticiones/autor,
  7 respuestas 429 con Retry-After de ~56 s (una cada ~11 peticiones): 359 de los 384 s fueron espera (94 %).

## Cambio (`scripts/enrich-reading-authors.py`)
- `CONTADOR`: `fetch` cuenta las peticiones, las esperas por 429 y sus segundos; salen en el registro de progreso y en las cifras de la pasada.
- `candidatos_lote`: una consulta SPARQL (POST a query.wikidata.org) con VALUES de 100 nombres (`LOTE`) en es, en, ca y mul,
  etiqueta o alias exactos y P31 Q5, más variantes (sin tildes, iniciales juntas o separadas, partículas en minúscula,
  mayúsculas). Mismo `fetch` (un hilo, Retry-After) y el mismo UA genérico.
- `run` en dos fases: 1) lotes para todos los pendientes: entidades de 50 en 50 para todo el lote y `choose()` sin cambios;
  2) por prioridad: fotos de los casados y, después, la búsqueda de uno en uno solo para «sin candidato» del lote.
- Lo no encontrado se guarda: `busqueda: "lote"` marca la búsqueda de uno en uno pendiente; tras ella (o si una anterior
  ya no encontró nada) el «no» vale `RECHECK_DAYS` (60 días).
- Orden: primero autores con novedades próximas (borrador o fecha futura) y después por número de libros publicados.

## Verificaciones
- Comparación con lo ya decidido (lote solo, sin el QID conocido): 200 casados → 196 aciertos, 0 fallos y 4 dudas
  (3 «sin candidato», que recoge el uno a uno; 1 «sin oficio», Mashiro). 100 ambiguos/sin oficio → 89 iguales, 8 «sin
  oficio → sin candidato», 3 casados de forma distinta (Jen Williams, Laura Dave, Emily Brontë), y el uno a uno de hoy
  decide igual que el lote (registros anteriores a la regla del alias del 25/12). 100 «sin candidato» → 100 iguales.
- Después (local, solo la fase de lotes, autores con más prioridad): 1.000 en 166 s y 2.000 en 401 s (0,20 s/autor,
  0,05 peticiones/autor, 7 esperas por 429 que suman 235 s). 803 casados; 829 a la espera del uno a uno.
  Estimación para 24.586: unos 82 min, una o dos pasadas.
- Pruebas sin red: `tests/test_autores_lote_sparql.py` (13 nuevas) y las del enriquecedor (`test_enrich_reading_authors_carga`,
  `test_autores_altas_bios` con el lote fijado a «no decide»), además de `test_author_names`, `test_autores_homogeneos`, `test_foto_*`,
  `test_carga_recuperada_dos_vueltas`, `test_reading_intake_failure_nonblocking` y las 4 de antes de cada push: todo en verde.
- `puerta_previa.py --lista`: 205 contratos (más de 50); el resto lo cubre Actions.

## Pendiente
- Ver en un run real de `reading-authors-sync.yml` las líneas «Lotes N/M … peticiones … 429 …» y que la lista se cubra en una o dos pasadas.
- La cola del uno a uno («sin candidato» del lote, ~40 % de los autores) avanza en cada pasada con el plazo que sobre,
  a ~13 s por autor: tardará semanas y solo recupera una pequeña parte (~2 % de los casados, según la comparación).
- Hueco conocido: un autor con una etiqueta que solo existe en gl/eu/fr/it/de/pt y un homónimo sin oficio en es/en/ca/mul
  queda «sin oficio» (1 de 200).
- Fila: `.ci/pendientes/actions/2026-12-26-autores-pendientes-por-lotes-run-5183225.md`.
