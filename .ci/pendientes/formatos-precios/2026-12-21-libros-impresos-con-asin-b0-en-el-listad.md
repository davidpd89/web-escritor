---
estado: "nota"
prioridad: "normal"
tarea: "Libros impresos con ASIN B0… en el listado no dan ISBN"
pr: ""
---
Ej. 21/12: una tapa dura de 2028 con ASIN B0H8Z34ZBR. Hoy cuentan como solo_digital. Abrir su ficha (detalles: ISBN-13) en la cola del lector cuando la fecha caiga en la ventana.
  - 23/12, rama claude/formatos-precios-datos-apply-records: las tapas B0 del listado ya no cuentan como solo_digital (impreso_sin_isbn, a .local/amazon-listados/impresos-b0.json). amazon_isbn_sueltos abre su ficha si la fecha cae en la ventana de la carga (60 días), lee el ISBN-13 y lleva la fila a fondo.jsonl. Falta: fusionar y ver en bucle.log líneas «Impreso B0 … isbn».
  - 24/12 (conciliación): fusionada #2764 (impreso_sin_isbn en scripts de main). Los bucle*.log del lector no tienen ninguna línea «Impreso B0 … isbn». Falta verlo en real.
