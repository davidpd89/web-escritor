# Minutos cancelados: medición del motivo (24/12/2026)

Fila: `.ci/pendientes/actions/2026-12-24-minutos-cancelados-10-013-de-63-560-min.md` (sigue abierta, con medición).

## Cambios

- `scripts/consumo_actions.py --cancelados`: cruza cada run cancelado con el siguiente run de su workflow y rama y
  clasifica la causa (push nuevo, update-branch del controlador, update-branch por la API de otro actor, merge de main
  en local, mismo commit, push seguido en main, sin run posterior). Sin `--jobs` pide los jobs solo de los cancelados
  (minutos de job reales, ~1.000 llamadas en 3 días). `--datos` guarda `todos_jobs` para releer sin red.
- `tests/test_consumo_actions.py`: clase `Cancelados` (todas las causas y la suma por causa).

## Medición (3 días hasta el 24/12, minutos de job)

| workflow | causa | runs | min job |
|---|---|---|---|
| Required merge gate (PR) | push nuevo en la rama (worker) | 94 | 5.153 |
| Required merge gate (PR) | merge de main en local, empujado | 10 | 882 |
| Required merge gate (PR) | update-branch por la API (davidpd89: cola local / jefe) | 20 | 794 |
| Required merge gate (PR) | update-branch del controlador de fusión | 11 | 566 |
| Required merge gate (PR) | sin run posterior | 4 | 319 |
| Required merge gate (PR) | mismo commit (reopened/ready) | 21 | 260 |
| Check content indexes (PR) | push nuevo en la rama | 45 | 979 |
| Check content indexes (PR) | resto (sin posterior, controlador, merge local) | 47 | 840 |
| Check content indexes (push main) | push seguido en main | 59 | 48 |

Gate cancelado por push del worker, por día: 22/12 39 runs / 3.162 min; 23/12 35 / 1.104; 24/12 (parcial) 5 / 50.

## Conclusión y decisión

- La causa principal es el worker empujando otra vez con la puerta a medias, no el controlador. La norma del 23/12
  (un solo push y PR lista) ya lo ataca y la curva baja.
- El controlador ya actualiza solo la PR de cabeza (una acción por pasada): 22 cancelados (773 min) en 3 días. No se
  cambia.
- Check content indexes en main ya tiene `cancel-in-progress: false` desde #2741 (23/12). Sus 59 cancelados en main
  son los pendientes que GitHub reemplaza por el del último commit (esperando en el environment): 48 min en total.
  Los 1.494 min de la fila eran de `pull_request`, que ya no corre (ADR 0009). No se toca.
- No se tocan el ruleset ni el auto-merge.

## Verificaciones

- `python -m pytest tests/test_consumo_actions.py`: 16 aprobados.
- Medición real ejecutada contra la API (3 días).

## Pendiente

- Volver a medir el 27/12: `python scripts/consumo_actions.py --dias 3 --cancelados`. Cerrar la fila si «push nuevo
  en la rama» del gate baja de 500 min en 3 días.
- Fuera de alcance: «main: push nuevo» suma 2.874 min en otros workflows de main (Deploy Pages, Contratos en main…).
