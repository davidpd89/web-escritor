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
  - 24/12 (medido): causa de que no publique desde el 22/12: el lanzador enlaza .local/reading-amazon-audit a %LOCALAPPDATA% y el árbol de publicación (LOCAL/main) quedaba fuera del repo; reading_catalogue_store lo rechazaba («Catálogo fuera del repo»), publish.log 23/12 18:21 y 18:39. Arreglo: árbol en .local/reading-amazon-audit-main + test. Registro local: 1414 fichas, peso_g 609, mas_vendidos 559, otros_papeles 95, tambien_vieron 53, traductores 38, ilustradores 26, tambien_compraron 3. data/ de main: siguen en 0 hasta que fusione la publicación.
