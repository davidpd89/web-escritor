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
