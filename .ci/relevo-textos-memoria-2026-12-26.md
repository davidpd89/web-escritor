# Carriles de textos sin catálogo en memoria: relevo en disco (26/12/2026)

Rama `agente/textos-preparador-memoria`; worktree `C:\GIT\web-escritor\.worktrees\textos-memoria`.

## Problema

Cada carril de `reading-texts.py run` ocupaba 700-940 MB privados durante horas, casi siempre esperando a la IA, con el PC
en 0,3 GB libres. Causa adicional encontrada: `main()` cargaba el catálogo del árbol para todas las órdenes y esa variable
seguía viva durante todo `loop()`, que además carga el de origin/main, así que **cada carril tenía dos catálogos**.

## Cambio

- `run` ya no carga el catálogo en `main()`.
- Carriles de chat web con `--refresh-data` (los de `textos_carril_unico.py`): modo relevo. Un hijo
  `reading-texts.py preparar` carga el catálogo, llama al mismo `pending()`, deja en `out/.cache/relevo/` la cabeza de la
  cola (1.500 libros más los demás de sus autores; con el catálogo real son 3.124), sus payloads en JSONL (se leen por
  desplazamiento) y 40+40 fichas candidatas de autor y editorial (sin reservar), y sale.
- Cerrojo `preparando.lock` con latido de 30 s: un solo preparador sirve a todos los carriles; uno muerto caduca a los 5 min.
- El carril aplica su estado (MAX_ATTEMPTS, motivos «stale») y lo guardado desde entonces (sello del fichero; si cambió,
  `saved_summary` con el payload guardado), es decir, lo mismo que `pending()`. Reservas, afinidad, `next_batch`,
  `cabe_en_el_chat`, conversación continua y validación, sin cambios.
- Pide otro relevo en segundo plano (sin huecos) si quedan menos de 300 libros con payload y la cola sigue, si main trae
  otro catálogo (`catalogo_en_main`, sin leerlo), cada hora, al cambiar de día o al agotarse sus fichas. Con el mismo
  catálogo reutiliza las fichas libres del relevo anterior (calcularlas eran 280 de los 442 s).
- Si el código en disco ya no es el del carril, el preparador sale con 3 y el carril acaba su turno.
- `--catalogo-en-memoria` vuelve al modo anterior. `--desde-final` y `--parte` siguen con el catálogo en memoria.
- Arreglado de paso: el hijo, lanzado con `Popen` sin descriptores, perdía su salida en Windows si el carril escribe a
  fichero (comprobado con un hijo mínimo: sin descriptores no llega «hijo escribe»; con ellos, sí).

## Medidas (catálogo real de 9843693b486, 29.096 textos copiados en una carpeta propia, IA falsa e instantánea, lotes de
10 con `--agrupar-autor --intercalar=2`, 270 libros; de uno en uno)

| | antes (origin/main) | después (relevo) |
|---|---|---|
| Memoria privada en espera, mediana (mín.-máx.) | 853 MB (616-862) | 93 MB (89-94) |
| Pico del carril | 1.063 MB | 299 MB (al importar el módulo; en régimen, 93) |
| Hueco respuesta → siguiente pregunta, mediana / p90 / máx. | 3,91 / 6,85 / 193,96 s | 0,14 / 0,20 / 12,63 s |
| Libros, ids, orden, source_hash y payload | 270 | idénticos en los 270 (27 lotes iguales) |

El máximo de «antes» (194 s) es la ficha intercalada de autor calculándose dentro del carril; el primer hueco de cada
ejecución (20,5 s antes y 12,6 s después) es el arranque del chat.

Preparador: en frío 442 s y pico 723 MB (catálogo 5 s, cola 115 s, payloads 43 s, fichas 280 s); con la caché y las
fichas del relevo anterior, **49 s y pico de 404 MB** (3 + 7 + 39 + 0 s). Uno solo a la vez para los cuatro carriles.

## Pruebas

- `tests/test_reading_texts_relevo.py` (nuevo, 12): mismos ids, orden y hash que con el catálogo en memoria (agrupando y
  sin agrupar); cabeza con los autores completos y relevo pedido antes de vaciarse; lo guardado por otro carril no se
  repite; preparador que muere a medias (excepción y proceso matado con cerrojo sin latido); preparador fallido sin
  relanzarse en bucle; main con otro catálogo; código nuevo → fin de turno; un solo preparador; `main()` sin catálogo;
  fichas solo del relevo; reutilización de fichas; salida del hijo en el registro del carril.
- `tests/test_reading_texts_*.py` + `test_lotes_adelantados`, `test_reading_author_texts`, `test_meta_worker_options`,
  `test_texto_proveedores_integracion`: `138 passed, 12 subtests passed in 15.69s`.
- `tests/test_reading_texts.py` (catálogo real): `82 passed in 141.20s (0:02:21)` (antes del rebase sobre #3173).
- Norma antes de cada push (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`): `62 passed`.
- Tras el rebase sobre 531c1b65d2f, las dos baterías juntas: `200 passed, 2 warnings, 36 subtests passed in 47.56s`.
- `puerta_previa.py --lista`: 279 contratos (>50): los cubre Actions. De los 16 locales, 132 passed y 1 failed:
  `test_claves_internas` (clave `textos_afines`), **que también falla en origin/main puro** (comprobado en una copia de
  sus ficheros); fila en `.ci/pendientes/actions/2026-12-26-test-claves-internas-rojo-en-origin-main.md`.

## Pendiente

- Ver en producción la primera hora: líneas «Relevo pedido» / «Relevo listo … pico N MB» en `carril-<ia>.log` y la
  memoria de los carriles. No se han reiniciado los carriles (no lo pedía la tarea): cogen el código en su próximo turno.
- El pico transitorio de 297 MB al importar `reading-texts.py` (antes también existía) se puede bajar aparte.
- `test_claves_internas` rojo en main (ajeno a esta rama).
