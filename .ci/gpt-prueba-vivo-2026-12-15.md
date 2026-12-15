# Prueba en vivo GPT Instant 15/12 (chat 6b20ea7e) — triaje del jefe

Comprobado en esta PR (fix/tarjeta-precio-formatos):
- (5) «— / 21,50 €» y «12,95 € / —»: la fila de papel nombra solo el formato que existe («Tapa blanda · 21,03 €»); sin papel no hay fila.
- Kindle/Audible sin libro → celda «Prueba gratis» de Kindle Unlimited / Audible con el tag del propio libro (sin tag, no sale).
- Caja de formatos única con borde azul (antes dorado/crema); editorial y páginas en líneas separadas (sin «·» colgando); cinta «Próximamente» ancha y entera (Playwright 1440 y 390 sobre producción con el CSS nuevo inyectado).

Pendiente (a tareas):
- (2/10, 9) Ficha: formatos que van a búsqueda genérica o sin tag (ej. ¡Pintamos! tapa blanda).
- (4, 17) Editoriales: «La Maleta Ediciones» sin enlace; directorio 37 vs 43 de Aguilar → recuento único.
- (6) Autores sin página (Carlos Tavares, Matthew Pellet, Rocío García Úbeda).
- (7, 8, 13) Textos de autor: FAQ dice que el botón abre la ficha (va a Amazon); «última publicación» → «registrada en nuestro catálogo»; «Un libro en Amazon» vago.
- (11) Título sucio Aguilar «Y así yo cuido el planeta» (autor+sello+título) → reparador en origen.
- (12) Fecha 1/1/2029 «Controversial book» → regla de fecha imposible en el reparador.
- (14) sr-only redundante «En Amazon en Amazon».
- (15) Filtro «Sin género indicado» da 0 → no ofrecer valores vacíos (samuel43 cubre numéricos).
- (16) H1 «Catálogo» genérico (SEO).
- (18) Interacciones: falta Playwright de filtros/ordenar en vivo (390×844, 320×568).
- Descartado (3): el título de la tarjeta va a Amazon por decisión previa.
