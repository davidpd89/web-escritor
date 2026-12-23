---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **El pulso y la autorreparación no corren desde el 11/12.** La tarea `web-escritor-aut…"
pr: ""
---
P1 **El pulso y la autorreparación no corren desde el 11/12.** La tarea `web-escritor-autorepair` está Disabled.
  - Arreglo: f3 hace que el pulso corra programado, sin LLM e independiente de la autorreparación, y que detecte rachas rojas y PR bloqueadas más de 60 min.
  - Falta: no hay workflow de pulso programado en .github/workflows; scripts/pulso.py sigue ligado a la tarea local y su cron/estado Disabled no se ha podido comprobar desde aquí. Tarea f3.
  - 23/12: verificado: pulso programado en empleados-latido.yml, 5/5 schedule verdes (último 51306649607) detectando rachas sin LLM. El aviso por ntfy sigue en la fila pulso-parado-desde-11-12.
