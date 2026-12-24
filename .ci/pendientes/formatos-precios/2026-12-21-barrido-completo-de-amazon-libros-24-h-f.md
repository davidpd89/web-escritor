---
estado: "nota"
prioridad: "alta"
tarea: "Barrido completo de Amazon libros 24 h (fondo de catálogo) y luego solo novedades y cambios"
pr: ""
---
El lector hoy barre por fecha. Añadir pasada por departamentos y relevancia con estado persistente (página por nodo), guardar todo en amazon-listados.json y comparar para actualizar solo lo nuevo o cambiado.
  - Fondo de catálogo en marcha (PR fondo): árbol hasta hojas, ciclos, fondo.jsonl + release amazon-fondo. Falta: aplicar al catálogo lo del fondo y un 2.º Edge si el ritmo no basta
  - 22/12: el motor (tarea web-escritor-amazon-listados, Edge 9276) estuvo parado desde la madrugada y perdió estado.json (carpeta wt-amazon-edge-lector recreada 17:04); relanzado 20:42, publica en catalogo-estado y release amazon-fondo. Medido sobre el barrido del día: el corte de novedades por la tarjeta más vieja perdía el 16 % de libros frescos; #2697 corta por la mediana y siembra las hojas desde arbol-barrido.json (antes solo leía la raíz p2). Falta: relanzar la tarea tras fusionar #2697 y ver en bucle.log novedades hoja a hoja
  - 24/12 (conciliación): #2697 fusionada el 22/12. La release amazon-fondo tiene fondo.jsonl.gz del 23/12 23:07. bucle-20261223-200451.log llega a vuelta 2 con 12.924 páginas, 2.217 hojas y 0 captchas, y se corta a las 04:04 del 24/12. Falta aplicar lo del fondo al catálogo.
