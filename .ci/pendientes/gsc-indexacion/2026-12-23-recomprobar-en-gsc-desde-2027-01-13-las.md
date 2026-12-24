---
estado: "[ ]"
prioridad: "normal"
tarea: "Recomprobar en GSC (desde 2027-01-13) las fichas de sello de 3-5 libros: deben pasar a «Excluida por noindex» y salir del sitemap"
pr: ""
---
Muestra del 23/12 (run 51339944129): 7 de 7 sellos con 3-5 libros sin indexar. Umbral PUBLISHER_THIN_MAX_BOOKS 2 -> 5 (271 sellos). Comprobar con gh workflow run gsc-sitemaps.yml -f muestra=194 -f enviar=false y .ci/gsc-indexacion-2026-12-23.md.
  - 24/12: se deja; fecha futura (recomprobar desde 2027-01-13).
