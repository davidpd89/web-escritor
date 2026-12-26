# Catálogo, autores y editoriales homogéneos — 26/12/2026

Encargo de David: que catálogo, autores y editoriales se vean, se usen y se programen igual. Rama `porto-homogeneo-filtros`,
PR **#3257** (https://github.com/davidpd89/web-escritor/pull/3257), con «NO FUSIONAR: falta que David vea las capturas» y sin
fusión automática.

## Punto de partida (corrige el encargo)

- Autores y editoriales **ya** compartían un único constructor (`render_hub_index`), el mismo `filter_panel` que el
  catálogo y el mismo JS (`reading-catalogue.js`, por `data-catalogue-hub`). `catalogue-authors.js/.css` son restos que
  ninguna página carga (`tests/test_indices_componente_comun.py` lo exige). `editoriales.js/.css` son del directorio de
  editoriales para escritores (`build-editoriales.py`), no del catálogo: fuera del encargo.
- Lo que sí estaba duplicado: buscador, fechas, vistas y orden escritos dos veces (catálogo / índices) y la tarjeta de
  autor y la de sello (misma estructura copiada).

## Tabla de piezas (comprobado en la web publicada, 390 px y 1366 px, salvo lo marcado)

### Listados

| Pieza | Catálogo | Autores | Editoriales | Igual / distinto | Qué hacer |
|---|---|---|---|---|---|
| Cabecera | h1 «Catálogo», «Resumen de la semana» y canales; atajos de tipo (Novela, Cómic…) | migas, antetítulo, h1, entradilla, test «¿Qué te apetece leer?» | migas, antetítulo, h1, entradilla | distinto | David decide. La entradilla y el h2 son texto útil para Google: no quitarlos |
| Buscador | rótulo sr-only + placeholder | rótulo como texto | rótulo como texto | distinto → **igual (PR)** | `search_box()` común |
| Panel: abrir / cerrar / «Ver N» | filter_panel | filter_panel | filter_panel | igual | — |
| Secciones al entrar | todas plegadas | «Tipo que escribe» abierto | «Tipo de libro» abierto | distinto → **igual (PR)** | plegadas |
| Riel plegado (iconos) | tipo, gen, sub, formato, páginas | solo grupo, género | solo grupo, género | distinto → **igual (PR)** | + época, grupo editorial, edad |
| Marcar, contador, `#hash` compartible, atrás, quitar uno | JS común | ✓ (script) | ✓ (script) | igual | — |
| Quitar todos | JS común | no comprobado (botón no visible tras recargar en el script) | ídem | pendiente | mirar a ojo |
| Fecha de publicación | desde + hasta | solo desde | solo desde | distinto → **igual (PR)** | `date_section()`; en índices «Último libro publicado hasta» |
| Vistas | interruptor «Incluir próximamente» + Kindle/Audiolibros | 3 pestañas | 3 pestañas | distinto → **igual (PR)** | `view_switch()`; Kindle/Audiolibros son del libro |
| Orden | recientes, antiguos, páginas, precio, valoración, ventas | último libro, destacados, nombre, nacimiento | último libro, destacados, nombre | mismo control, opciones propias | `sort_select()` común; + «Libros en el catálogo · de más a menos» |
| Paginación | catalogue_pager | catalogue_pager | catalogue_pager | igual | — |
| Sin resultados | «No hay libros con estos filtros» | «No hay autores…» | «No hay sellos…» | igual | — |
| Contador | «23.434 libros» | h2 «Los autores» + «3.648 autores» | h2 «Los sellos» + «1.815 sellos» | distinto (h2) | mantener h2 (SEO) |
| Tarjeta | portada sin caja, fecha, título serif, autor, editorial·páginas, género, sinopsis | caja blanca con filete de color del género, foto o iniciales, «Último libro · fecha», chips, recuento, Ver ficha, «Sus libros en Amazon» | igual que autores con portada del más vendido | autores = sellos (ahora **una función `hub_card`**); catálogo distinto | David decide si la caja con filete se queda o se quita |
| Enlaces de Amazon | 0 sin tag / 0 sin sponsored | 0 / 0 | 0 / 0 | igual | — |
| Barra inferior móvil | Ordenar · Filtrar | igual | igual | igual | — |
| Pie de afiliados | no lo detectó el script | ídem | ídem | pendiente | mirar a ojo |

### Fichas

| Pieza | Libro | Autor | Sello | Igual / distinto | Qué hacer |
|---|---|---|---|---|---|
| Cabecera | portada, insignia, título, autor; caja «Formatos y precios» con botón Amazon (`bk-firma`, `bk-compra`) | foto redonda, antetítulo, h1, «Nació», recuento; tarjeta «Empieza aquí» | h1, datos del sello | distinto | PR 2: cabecera común con la rejilla `bk-firma` |
| Desplegables | `bk-caja` (3) | `catalogue-author-text` (4–9) | 1–6 | distinto | PR 2: `bk-caja` |
| Carruseles | «También te puede interesar» | libros y sagas (1–2) | novedades y sagas (1–2) | parecido | reutilizar el de la ficha |
| Preguntas frecuentes | `bk-preguntas` en `bk-caja` | `catalogue-faq` | `catalogue-faq` (el sello pobre no tiene) | distinto | PR 2: `bk-preguntas` |
| Barra inferior móvil | `bk-fija` | no hay | no hay | distinto | PR 2: `bk-fija` con «Sus libros en Amazon» |
| CSS | `ficha-libro.css` | no lo carga | no lo carga | distinto | cargarlo en las dos |
| Amazon | 0 sin tag / 0 sin sponsored | 0 / 0 (J.K. Rowling, 342 enlaces) | 0 / 0 (Ivrea, 289) | igual | — |
| Pocos datos | — | Paul Mirande: libros, obra, señales, FAQ | 3 Capibaras: novedades, «este sello», libros, fuentes (sin FAQ) | aguantan | sin huecos visibles |

## Filtros

- Sirven a los tres: tipo de libro, género, fecha de publicación, búsqueda, vista (publicados, próximos, novedades).
- Solo del libro: formato y precio, páginas, edición, Kindle Unlimited, «Traducido a», sagas en orden.
- Cobertura con los datos actuales (3.807 autores y 1.843 sellos del índice; `.ci/capturas-homogeneo/cobertura-filtros.json`, en local):

| Candidato | Autores | Sellos | Decisión |
|---|---|---|---|
| Género / tipo de libro | 100 % | 100 % | ya están |
| Grupo editorial | 96 % | 21 % (no independientes) | ya está; en sellos no llega al 40 %, se mantiene por ser el que había |
| Época (nacimiento) | 44 % | — | ya está |
| Vivo o fallecido | 44 % con fecha; fallecido sabido solo en 11 % | — | **no**: «vivo» saldría de que falte la fecha de muerte |
| País | 36 % | — | no (< 40 %) |
| Con foto | 38 % | — | no (< 40 %) |
| Con libro de saga | 27 % | 13 % | no (< 40 %) |
| Con próximo lanzamiento | 27 % | 20 % | ya cubierto por la vista «Incluir próximamente» |
| Con novedades (último año o próximo) | 88 % | 90 % | casi todos lo cumplen: no separa; se añade `#estado=novedades` (7 días, como el catálogo) |
| Idioma | sin dato en autores | — | no |
| Tamaño del catálogo | 100 % | 100 % | **sí, como orden** «Libros en el catálogo · de más a menos» (el JS ya tenía `libros_desc`) |

## Comprobado

- HTML del catálogo (p1 y /kindle/) y `render_filters`: idéntico byte a byte a origin/main.
- Tarjetas de 2.779 autores y 392 sellos (muestra de 3.000 libros): idénticas a origin/main.
- Panel de autores y sellos en móvil (Playwright): abrir, marcar, «Ver N», cerrar, contador, hash, atrás, quitar uno, sin resultados.
- Tests: `test_indices_componente_comun.py` (+4), `test_guia_indices_componente_comun.py`, `test_reading_panel_facetas.py`,
  `test_t21_…`, `test_catalogo_buscador_sin_js.py`, `test_reading_catalogue_font_subset.py`, `test_reading_publisher_card.py`,
  puerta rápida de la norma, `test_builders_lf.py`, `test_scripts_sin_salida_al_importar.py`, `test_salida_qa_js.py`,
  `test_html_eventos.py`: pasan. `import-reading-sheet.py --check` OK. Main verde (run 51993154342) antes del push.
- Capturas en `C:/GIT/web-escritor/.ci/capturas-homogeneo/` (`antes-*` web publicada; `despues-*` índices de muestra pintados en local).
  Navegadores: uno a la vez, sin ventana, perfil temporal, cerrados por PID (comprobado con tasklist).

## Pendiente

- CI de #3257 (no la he seguido): `test-a11y-sr-only-controls-not-tabbable.py`, `test_reading_catalogue_approved_design.py`,
  `test_reading_format_pages.py` y la puerta completa (351 contratos; los 16 locales pasaron de 10 min, fila en
  `.ci/pendientes/actions/`).
- David: ver las capturas y aprobar o no (interruptor en lugar de pestañas, panel plegado, iconos nuevos del riel).
- `assets/guia-web.js`, zona autores: el paso de `[data-catalogue-views]` describe tres opciones; cambiarlo obliga a
  subir la versión del asset en todo el sitio.
- PR 2 (fichas), sin empezar: cargar `ficha-libro.css` en autor y sello y usar `bk-caja`, `bk-preguntas` y `bk-fija`
  en `render_author` y `render_publisher`; empezar por las preguntas frecuentes y la barra inferior.
- Tarjeta de libro frente a tarjeta de autor y sello (caja con filete de color): decisión de diseño de David.
- Quitar `assets/catalogue-authors.js/.css` (restos sin uso) en una PR aparte.
