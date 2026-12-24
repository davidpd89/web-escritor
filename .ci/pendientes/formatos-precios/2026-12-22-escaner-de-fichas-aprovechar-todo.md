---
estado: "nota"
prioridad: "alta"
tarea: "Escáner de libros/autores: analizar todo lo descargado y usarlo en la web"
pr: ""
---
David 22/12: biografía completa de autor, libro más popular, todos sus libros; «también compraron» como relacionados; más categorías; nº de más vendidos por género al filtrar; formatos (bolsillo), páginas, otros idiomas y banderas. Datos para las fichas IA (los procesos de textos siguen parados). No dar por hecho mientras quede un campo sin usar.
  - 23/12 inventario (rama jefe/escaner-aprovechar-todo, informe .ci/escaner-aprovechar-todo-2026-12-23.md). En datos ya: páginas, saga, migas→categorias_amazon, bolsillo (formato propio), idioma (retira a borrador), peso/medidas, traductores/papeles, también compraron/vieron→tambien_compraron/tambien_vieron (relacionados), más vendidos, foto de autor. Nuevo en esta PR: página de autor → reading-authors.json (amazon_biografia+origen, amazon_libro_popular, amazon_libros, amazon_total_libros, amazon_leido); medido con amazon-autores.json real: 569 autores, 319 bios, 350 con libro popular. Falta para [x]: que una publicación de la auditoría lo lleve a main. Sin capturar: otras ediciones en otros idiomas/banderas, nº de más vendidos por género al filtrar (mas_vendidos_en → semillas de carga, pendiente). Diseño, con David: pintar libro más popular y lista completa en la ficha de autor, banderas de idioma, nº de más vendidos al filtrar, también compraron como bloque propio.
  - 24/12 (worker escaner2): libro popular y nº de títulos en «Su obra en este catálogo», sameAs de Amazon en el Person; bio, lista completa, idiomas y más vendidos por género al informe .ci/escaner-aprovechar-todo-2-2026-12-24.md (para David / tubería de textos).
  - 24/12 (conciliación): fusionada aquí «Fase 4 ADR 0011: páginas de autor» (#2630 fusionada; la bio con voz propia y la foto van con este inventario). Sigue abierta: lo pintado (libro popular, lista completa, banderas) está en la lista de David.
