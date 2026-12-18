# fusion-015: inanición de la cola en serie (18/12/2026)

PR: #2451 (borrador hasta pasar la puerta). Fila: `.ci/pendientes/actions/2026-12-17-fusion-015-*`.

## Cambios
- `scripts/merge_controller.py`: `plazo_ci()` (p90 de primer inicio a última terminación de los obligatorios en las PR abiertas en verde; sin muestras, None), `ultima_actividad()` (commit de la cabeza o último check que empezó/terminó) y `estancada()`. `decidir()` emite `ceder` para la cabeza que solo espera o actualiza sin efecto pasado el plazo, y cede a la siguiente que pueda actualizar o fusionar; el motivo queda en el JSON y en el resumen del job. No se comenta en la PR (cada pasada repetiría el comentario).
- Recupera el turno sin memoria: la actividad se relee en cada pasada, así que un SHA nuevo o un check que cambia la devuelve al primer puesto.
- Rojo y DIRTY ya se apartaban (`apartar`); lo que bloqueaba era `esperar` y `actualizar` sin efecto.
- `tests/test_merge_controller.py`: plazo p90, cabeza bloqueada cede, actualizar sin efecto cede, recupera el turno (SHA nuevo, check que se mueve, verde), una sola PR sin regresión, si la siguiente no avanza se conserva `esperar`, apartar sigue su camino.

## Verificado
- `pytest tests/test_merge_controller.py` 28 pasan; con test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas y test_git_rutas_nul: 82 pasan.

## Pendiente / fallos
- `puerta_previa.py -j 4` (25 contratos) pasó de 560 s en local sin imprimir resultado: no hay veredicto local; la cubre Actions.
- La fila sigue `[ ]`: `[x]` tras verlo en main. Sin probar contra GitHub real (commitFecha se lee con `gh api commits/<sha>`).
