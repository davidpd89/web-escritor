---
estado: "[ ]"
prioridad: "normal"
tarea: "Reflow: corregir en origen F.2 (texto 200%) en /recomendaciones/audiolibros y /kindle (overflow 293 px a 320), /recomendaciones/pagina/N (clips=4) y portada (14-60 px)"
pr: "#2758"
---
Medido en los 20 últimos runs rojos de Sitewide Reflow (21-23/12, p. ej. runs 51253454549, 51112645528): paso «Enforce F.2 text-resilience findings». Fallo real de la web, no del check. Arreglo permanente: CSS de las páginas de formato y paginación que respete resize-text-200 y text-spacing; el gate F.2 ya lo vigila. Tarea nueva.
