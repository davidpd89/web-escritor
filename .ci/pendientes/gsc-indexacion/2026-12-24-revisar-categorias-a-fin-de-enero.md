---
estado: "[ ]"
prioridad: "normal"
tarea: "Mirar a fin de enero de 2027 si las páginas de categoría (/recomendaciones/categorias/) traen visitas; si no, retirarlas como las de género"
pr: ""
---
El 24/12 se retiraron las páginas de género (/recomendaciones/generos/): 55 clics en cuatro semanas entre 35 páginas. Sus URL redirigen a las de categoría, que se publicaron el 23/12 y aún no tienen datos.
  - Qué hacer: el 31/01/2027 sacar de Search Console los clics e impresiones de enero de /recomendaciones/categorias/ (scripts/gsc_rendimiento.py ya las cuenta aparte, tipo «categoria»).
  - Si entre todas no pasan de 100 clics al mes, retirarlas con el mismo método: 301 al catálogo filtrado o al catálogo, y config/generos-retirados.json apuntando a /recomendaciones/.
