# t15 — recorrido fuera del catálogo (2026-12-24)

Web probada: https://davidportodiaz.com. WebKit en iPhone 13, iPad (gen 7) y escritorio, con Playwright en Actions (rama temporal `qa/azar-t15`, ya borrada). Muestra: 60 fichas, 20 autores, 20 editoriales y las categorías de primer nivel, repartidas en 3 trozos por dispositivo (9 jobs).

## Resultado
Los dos runs terminaron en success (el guion no falla el job, solo lista). El run 1 dio ~640 avisos; casi todos eran falsos positivos del guion. Se corrigió el guion y se repitió (run 51669877996): quedan 12 a 18 avisos por trozo.

### Falsos positivos del guion (descartados, comprobados a mano)
- TEXTO CORTADO: eran `span.sr-only` («en Amazon (otra pestaña)») con 1 px de ancho. Corregido.
- IMAGEN NO CARGA: contaba imágenes aún sin terminar de cargar (lazy). Las URL del log estaban truncadas; las completas dan 200. Corregido (solo `complete && naturalWidth===0`); no reaparecen.
- FORMATOS FICHA ≠ TARJETA: el guion leía mal las celdas de formato. La ficha de «Guerra de dragones» sí tiene audiolibro y su compra con etiqueta. Corregido.
- TITULO FICHA ≠ CATALOGO: la ficha usa título corto y el catálogo el completo; es diseño. Desactivado.
- VOLVER ATRÁS (120 avisos): la tarjeta abre la ficha con `target=_blank` (pestaña nueva), así que «volver atrás» no aplica y el catálogo conserva filtros y posición en su pestaña. El test no es válido tal cual. Pendiente: probarlo cambiando a la pestaña nueva y volviendo (o un clic con cmd/ctrl).

### Hallazgos reales o por confirmar
- `/recomendaciones/autores/jaime-pasquier/` da 404 en vivo, y los enlaces `/autores/esperanza-tovar-moratalla/`, `/autores/jaime-moreda-santamaria/` y `/libros/la-vida-virtuosa-sabiduria-antigua-para-la-vida-moderna-9798240837814/` también (comprobado con curl). Es probable que la muestra (`muestra.json`) esté desfasada y esas páginas ya no existan, pero conviene confirmar que ningún enlace interno ni sitemap apunta a ellas. Gravedad: baja. Sin PR (no hay arreglo seguro sin saber el origen). Solo en la muestra de autores, los 3 dispositivos.
- Sin hallazgos de: enlaces de compra sin etiqueta de afiliado, desbordes horizontales, textos repetidos, menú móvil, buscador, Anterior/Siguiente (salvo los 404 anteriores), errores JS.

## Pendientes
- Repetir el volver atrás con pestaña nueva.
- Aclarar el origen de los 404 de autores (¿muestra vieja o enlace vivo?).
- Cambios de diseño: ninguno propuesto.
- No se tocaron `assets/reading-catalogue.js` ni `scripts/build-reading-catalogue.py`.

## Procesos
Sin navegador local ni procesos en segundo plano. Rama temporal `qa/azar-t15` borrada del remoto.
