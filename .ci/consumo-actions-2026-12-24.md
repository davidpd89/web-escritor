# Consumo de Actions, 1 día con jobs (24/12/2026)

Primer informe real con el método nuevo de `scripts/consumo_actions.py` (#2848): una recogida y el análisis después sin red.

## Recogida

- `consumo_actions.py --dias 1 --jobs --datos .local/consumo-actions-1d-2026-12-24.json`, a las 04:25 UTC (fuera de la carga de las 22:05/23:05 UTC).
- **2.040 llamadas a `gh api` en 261 s, sin ningún 403 ni otro error** (las contó un envoltorio que cortaba en el primer 403). 0 runs sin detalle.
- La ventana va del 23/12 04:25 al 24/12 04:25 UTC, así que mezcla horas de antes y de después de ADR 0009 (#2741 10:27, #2754 11:09).
- JSON de 39 MB en `.local/` del worktree (no se versiona).

## Análisis (`--desde-datos --medidas`, y `--cancelados`)

Runs 2.019 · min de reloj 21.356 · **min de job 17.114** · cancelados 431 · fallidos 109 · fantasmas 0. Main en rojo 9,7 h; PR con la puerta en rojo alguna vez 23/137 (17 %); relanzados 12.

Top 10 de workflows por minutos de job: Required merge gate (PR) 5.576 · Check content indexes (push) 1.674 · Check content indexes (PR, antes de ADR 0009) 1.516 · Generados en main 1.101 · Contratos en main (dispatch) 621 · Sitewide Reflow QA (push) 580 · Contratos en main (push) 515 · Higiene (push) 402 · Deploy Pages (push) 393 · Reading catalogue intake (dispatch) 385.

Top 10 de jobs: puerta/Construir generados 1.232 · Generados en main/Construir y guardar 1.101 · puerta/public-artifact-contract 1.063 · content-indexes catalogo 1.043 · paginas 1.023 · general 881 · puerta/Contratos Python 3/3 621 · Deploy Pages/build 605 · Contratos Python 2/3 600 · 1/3 580.

Rojos repetidos (firma workflow/job/paso): puerta «Exigir que las comprobaciones previas…» 63× y «Exigir que contratos…» 33× (son el reflejo de otros rojos); Controlador de fusión «Pasada del controlador» 25× (del 23/12 07:52 al 11:46, después todo verde: ya resuelto); puerta/Construir generados «Arquitectura de CI» 18×; Visual regression 15×; Recommendations browser QA «Validate reading catalogue…» 13×; Contratos en main 1/2 8× y 2/2 6×; Sitewide Reflow 4 a 5× por shard.

Cancelados: **4.257 de 17.114 min de job (25 %)**. Required merge gate 1.802 min en 79 runs (update-branch por la API 18/607, merge de main empujado 4/594, push nuevo 32/522, mismo commit 16/257, controlador 5/204); Check content indexes 620 (sobre todo de PR antes de ADR 0009; en push son pendientes coalescidos y casi no gastan); Higiene 318 min en 16 runs.

Antes y después de #2754 (23/12 11:09): la puerta pasó de 4.053 min de job en 74 runs a 1.522 en 147.

## Comparación con la fila de minutos cancelados

La fila `2026-12-24-minutos-cancelados-*` sigue abierta: el 16 % de 3 días sube al 25 % en este día, pero lo pesa la mañana del 23/12, antes de ADR 0009. Las causas coinciden con la medición de 3 días (pushes de workers y update-branch desde local, no el controlador). Le he añadido la nota con estos datos y se mantiene la medición prevista para el 27/12.

## Resultado

- Sin 403: la fila `2026-12-24-medir-actions-con-jobs-3-dias-4-850-llam` queda borrada.
- No he encontrado un arreglo pequeño y claro de un workflow que corra de más. Check content indexes ya está coalescido (#2741), el controlador ya no da rojo y Generados en main corre una vez por push a main, que es lo que le toca. Higiene usa `group: …-run_id` (en push no se cancela por concurrencia), así que sus 16 cancelados vienen de fuera, de una cancelación a mano o por API. Lo apunto en la fila de cancelados y no abro una fila nueva.

## Pendiente

- Medir de nuevo el 27/12 (`--dias 3 --cancelados`), tal como dice la fila de cancelados.
- Para varios días con `--jobs`, recoger un día cada vez (unas 2.000 llamadas por día sin 403) y no 3 días de golpe.
