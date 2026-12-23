---
estado: "[x]"
prioridad: "normal"
tarea: "B) data/bot-books.json (1.805 de 26.125 libros; regenerar entero ≈25 MB rompe test-book-f…"
pr: ""
---
B) data/bot-books.json (1.805 de 26.125 libros; regenerar entero ≈25 MB rompe test-book-finder). NO regenerar entero ni subir el tope. Rediseñar como índice compacto solo con los campos que se consumen (o troceado), generado por el builder de cada carga, consumidor y test-book-finder ajustados, contrato --check de cobertura total. Estado: hecho en la PR jefe13 (índice en 16 trozos, 26.125/26.125, 11,9 MB, publicado en recomendaciones/, --check de cobertura). Causa: data/ no se publicaba (404). Pendiente CI/fusión y despliegue del worker (David).
  - 23/12: verificado en vivo. https://davidportodiaz.com/recomendaciones/bot-books.json responde 200 (scripts/build-bot-index.py, #2371 fusionada)
