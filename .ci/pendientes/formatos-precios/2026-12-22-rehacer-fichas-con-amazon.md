---
estado: "[ ]"
prioridad: "alta"
tarea: "Rehacer uno a uno los procesos de fichas con lo nuevo de Amazon antes de reactivarlos"
pr: ""
---
Rehacer uno a uno los procesos de fichas (textos, textos-meta, gemini-meta, expertos; tareas desactivadas) con lo nuevo de Amazon antes de reactivarlos. No reactivar hasta entonces. Decidir también si la tarea web-escritor-amazon (Edge 9275, fichas+autores) sigue
  - 23/12 textos-meta: hereda reading-texts.py (--proveedor meta solo cambia el envio) y ya coge #2811; test test_textos_meta_hereda_amazon.py; prueba en seco 5 libros 13/14 bloques validos; informe .ci/textos-meta-rehacer-2026-12-23.md. Sigue desactivada (la reactiva el jefe). Quedan gemini-meta y expertos.
  - 23/12: textos rehechos con Amazon (#2811) y tarea web-escritor-textos REACTIVADA (22:05; bucle.py reintenta el fetch). textos-meta en p111 (prueba en seco). Faltan gemini-meta y expertos.
