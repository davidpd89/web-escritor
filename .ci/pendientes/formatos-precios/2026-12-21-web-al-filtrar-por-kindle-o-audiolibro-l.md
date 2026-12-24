---
estado: "[ ]"
prioridad: "alta"
tarea: "Web: al filtrar por Kindle o audiolibro, la tarjeta muestra la portada de ese formato"
pr: ""
---
Necesita portada por formato (misma lectura que el carrusel). Sin portada del formato, la general.
  - diseño, con David.
  - 23/12: hecho en código (lector de fichas y listados guardan portadas_formato por ASIN; la carga la baja al almacén; la tarjeta cambia solo la imagen en la vista Kindle/audiolibro). Hoy 0 en la web; llegarán con las próximas lecturas del lector. Informe .ci/portada-por-formato-2026-12-23.md
  - 24/12 (conciliación): David 23/12 SÍ. El código está en main (format_cover_attrs), pero producción /recomendaciones/ tiene 0 data-cover-kindle/audiolibro y data/ de main 0 portadas_formato. Falta el dato del lector.
