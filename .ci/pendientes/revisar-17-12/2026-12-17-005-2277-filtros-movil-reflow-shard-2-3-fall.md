---
estado: "[x]"
prioridad: "normal"
tarea: "#2277 (filtros móvil): `reflow shard 2/3` falla (15/12 00:55) por text-resilience: /recom…"
pr: "#2277, #2280"
---
#2277 (filtros móvil): `reflow shard 2/3` falla (15/12 00:55) por text-resilience: /recomendaciones/pagina/65 clips=4 en 320/390/768 con resize-text-200 y text-spacing. #2280 (CLEAN) pasa → causa probable en #2277 (tarjeta/panel). Comprobar al acabar el run; si es suyo, arreglar el recorte (min-width:0/overflow-wrap en la pieza que recorta) y no relanzar a ciegas.
  - 23/12: obsoleta. #2277 fusionada el 15/12; reflow-sitewide ya no es obligatorio en la PR (ADR 0009 #2366; transicion vacía en config/checks-requeridos.json)
