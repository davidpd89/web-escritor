---
estado: "[ ]"
prioridad: "baja"
tarea: "Medir Actions con --jobs 3 días = ~4.850 llamadas: GitHub cortó con 403 secundario (301 runs sin detalle, 8 min sin API para todos)"
pr: ""
---
consumo_actions.py --dias 3 --jobs hizo ~4.850 llamadas en paralelo: 301 runs sin detalle y 403 de límite secundario unos 8 min para cualquier gh del usuario (24/12 00:53).
  - Arreglo en esta PR: --datos guarda lo recogido (escritura atómica) y --desde-datos analiza sin red; --medidas da mediana/p90 por workflow y job, top 10 y rojos repetidos.
  - Método: una sola recogida por informe, analizar después con --desde-datos; no lanzar --jobs de varios días en horas de carga.
  - 24/12: --desde-datos ya en scripts/consumo_actions.py de main (#2848); falta usarlo en un informe real sin 403.
