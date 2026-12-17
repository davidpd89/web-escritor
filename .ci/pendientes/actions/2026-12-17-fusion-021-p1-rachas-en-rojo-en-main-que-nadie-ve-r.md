---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguido…"
pr: ""
---
P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguidos y `recommendations-browser-qa` 16.
  - Arreglo: f1 para resilience y a3 para browser-qa. La detección automática de rachas va en f3.
  - Falta: reading-failure-resilience sigue en failure en main (runs 50150494898 y 50138826450); su run 50152890396 estaba pendiente. recommendations-browser-qa ya verde en main (50152890384). La detección automática de rachas (f3) no existe aún (scripts/pulso.py no la tiene).
