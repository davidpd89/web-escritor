---
estado: "nota"
prioridad: "alta"
tarea: "Motor de listados Amazon: cerrarse al terminar todos los géneros (no 24 h fijo)"
pr: ""
---
David 22/12: el barrido debe ir filtro a filtro, guardar todo, presente/futuro primero, actualizar en la web lo que cambie y cerrar cuando haya pasado por todos los géneros.
  - Triaje 23/12: #2701 en main (Barredor.pendiente False al terminar la vuelta; publica y sale). Falta verlo cerrar en bucle.log.
  - 24/12 (conciliación): no se ha visto el cierre. bucle-20261223-200451.log se corta a las 04:04 del 24/12 en vuelta 2 con 79.731 en cola, sin ninguna línea de fin de vuelta.
  - 24/12 06:48 (p139): el lector NO murió. python PID 37916 (reading-amazon-audit.py run --hours 23.5 --barrido 1, lanzado 23/12 20:05 por amazon-edge.cmd, Edge 9275 escuchando) sigue escribiendo: última línea 06:44:59, vuelta 2, 15.411 páginas, cola 77.244, captchas 0. El «corte a las 04:04» era la foto del log en ese momento; único hueco >10 min: 05:17-05:31. Sin fin de vuelta todavía (cola ~2.300/h: quedan días). Falta ver el cierre cuando la cola llegue a 0.
