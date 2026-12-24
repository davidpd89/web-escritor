# Barredor y lector de listados Amazon (Edge 9275) — 24/12/2026 (p139)

## Medido (06:48)
- Proceso vivo: python PID 37916, `reading-amazon-audit.py run --hours 23.5 --barrido 1`, lanzado el 23/12 a las 20:05 por `amazon-edge.cmd` (tarea web-escritor-amazon); Edge 9275 escuchando.
- Log `C:\GIT\wt-amazon-edge-lector\.local\amazon-edge\bucle-20261223-200451.log`: última línea a las 06:44:59, vuelta 2, 15.411 páginas, cola 77.244, captchas 0. El «corte a las 04:04» era solo la foto del log en ese momento. Único hueco de más de 10 min: de 05:17 a 05:31.
- Líneas «Impreso B0»: 0. El recuento «impresos B0 sin ISBN» sí crece (de 10.909 a 15.374).

## Causa de que no haya líneas B0
No es un fallo: `loop()` en `scripts/reading-amazon-audit.py` solo llama a `suelto_turn` (`Sueltos.turno` → `turno_impreso`) cuando no quedan fichas, listados ni autores. Mientras dure el barrido (77k en cola, unas 2.300 por hora) no le llega turno.

## Cambios
- Nota añadida a las dos filas de `.ci/pendientes/formatos-precios/` (motor-listados-cierra-al-acabar y libros-impresos-con-asin-b0). No se ha borrado ninguna porque ninguna está verificada.
- Sin cambios de código; no he tocado ni relanzado el proceso.

## Pendiente
- Ver la línea de fin de vuelta y el cierre del motor cuando la cola llegue a 0.
- Ver «Impreso B0 … isbn» después del barrido. Si se quiere antes, el jefe decide si darles turno intercalado.
