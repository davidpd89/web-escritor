---
estado: "[x]"
prioridad: "normal"
tarea: "P2 **Riesgo de la cola en serie:** a unos 35 min por candidato, salen 1,7 fusiones por ho…"
pr: "#2451"
---
P2 **Riesgo de la cola en serie:** a unos 35 min por candidato, salen 1,7 fusiones por hora.
  - Arreglo: protección contra la inanición de la cabeza de cola en el controlador; medir con las métricas. Sin tarea hasta que el controlador esté en modo real.
  - Falta: protección contra la inanición de la cabeza de cola no implementada (scripts/merge_controller.py sin ella); el controlador ya está en modo real desde 17/12 12:31 y no hay tarea.
  - Hecho en #2451 (18/12): `ceder` en scripts/merge_controller.py; plazo = p90 de la CI medida en las PR abiertas en verde (`plazo_ci`). Pasar a [x] tras verlo en main.
  - 23/12: ceder/plazo_ci en main (merge_controller.py), sin verificar en real: el controlador está detenido por el ruleset (51324397692, #2762).
  - 23/12: no aplica con la arquitectura vigente: el controlador en modo real solo actúa sobre PR con la etiqueta (39 pasadas seguidas «sin PR candidatas»); todas las PR van por auto-merge nativo y el ruleset de 2 checks sin strict es decisión de David (velocidad, #2762). Sin caso real posible; se cierra.
