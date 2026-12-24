---
estado: "nota"
prioridad: "normal"
tarea: "Aplicar al catálogo los campos de ficha guardados y no usados: páginas, editorial, migas, fecha"
pr: ""
---
apply_records solo aplica formatos, sinopsis, edad, PVP, portada, Audible y valoración. Páginas y migas (categoría) están al 100 % en los registros.
  - Triaje 23/12: código en main (páginas, saga y migas #2638; papeles, fecha, medidas y relacionados #2702; traductor/ilustrador con fuente #2743). Editorial descartado a propósito (el sello lo fija la ingesta). En datos de main 0 libros con saga_amazon/traductores: el registro publicado es del 20/12; falta que fusione una publicación de la auditoría (#2689 abierta).
  - Medido tras fusionar #2689 (0ae1521, 23/12): 19 libros con saga_amazon y 519 con categorias_amazon; traductores, otros_papeles, tambien_compraron, mas_vendidos_amazon y peso_g siguen en 0, falta una publicación con la ficha completa.
  - 24/12 (conciliación): fusionadas aquí «Byline con papeles» y «Relacionados de Amazon» (mismo pendiente). data/ de main 8b3e0bd: 19 saga_amazon y 519 categorias_amazon; traductores, ilustradores, otros_papeles (narrador), tambien_compraron/vieron, mas_vendidos_amazon y peso_g siguen en 0. El registro data/reading-amazon-audit.json publicado tiene 422 fichas, la última del 22/12, sin esos campos. Falta una publicación de la auditoría con la ficha completa.
