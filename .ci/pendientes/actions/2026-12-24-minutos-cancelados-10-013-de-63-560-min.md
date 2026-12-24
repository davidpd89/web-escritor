---
estado: "[ ]"
prioridad: "normal"
tarea: "Minutos cancelados: 10.013 de 63.560 min de job en 3 días (16 %); Required merge gate 4.802 y Check content indexes 1.494"
pr: ""
---
Minutos de job cancelados: 10.013 de 63.560 (16 %) en 3 días; Required merge gate 158 de 448 runs cancelados (248 ramas), 4.802 min; Check content indexes 1.494 min.
  - Causa probable: concurrencia cancel-in-progress por push nuevo o update-branch del controlador sobre una PR que ya tenía la puerta a medias.
  - Arreglo permanente propuesto: medir el motivo (añadir a consumo_actions el cruce de cada run cancelado con el siguiente run de su rama y su evento) y, si es el controlador, que solo actualice la PR siguiente de la cola. Sin cambio en esta PR.
  - 24/12: sigue abierta, sin medición del motivo; en main 3 días: Check content indexes 58 cancelados de 105.
  - 24/12 medido (consumo_actions --cancelados, 3 días, min de job): Required merge gate 160 cancelados = push nuevo del worker 94 runs/5.153 min, update-branch por la API desde local (davidpd89) 20/794, merge de main en local 10/882, controlador de fusión 11/566, mismo commit 21/260. Check content indexes en main 59 cancelados = solo 48 min (cancel-in-progress ya false desde #2741; son los pendientes coalescidos); sus 1.494 min eran de pull_request, que ya no corre (ADR 0009). El controlador ya actualiza una PR por pasada: no se cambia. Gate cancelado por push del worker: 22/12 39 runs/3.162 min, 23/12 35/1.104, 24/12 5/50 (norma 23/12: un push y PR lista). Volver a medir el 27/12 con --dias 3 --cancelados; cerrar si push nuevo < 500 min.
  - 24/12 05:30 (1 día, --jobs, 2.040 llamadas sin 403; informe .ci/consumo-actions-2026-12-24.md): cancelados 4.257 de 17.114 min de job (25 %). Required merge gate 1.802 min en 79 runs; causa (--cancelados): update-branch por la API 18 runs/607 min, merge de main empujado 4/594, push nuevo 32/522, mismo commit otro disparo 16/257, update-branch del controlador solo 5/204. Tras #2754 (23/12 11:09) la puerta baja de 4.053 a 1.522 min de job. Higiene 16 cancelados/338 min con grupo por run_id: la cancelación viene de fuera, no de concurrency.
