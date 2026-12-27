# Fichas de autor y de sello como la ficha de libro — 27/12/2026

PR 2 del trabajo homogéneo (la 1 es #3257, filtros). Rama `porto-homogeneo-fichas`, desde origin/main 7c5cdf72d22.
**NO FUSIONAR: falta que David vea las capturas.**

## Cambios

- `scripts/build-reading-catalogue.py`: piezas comunes sacadas de `render_book` (`ficha_migas`, `ficha_cabecera`,
  `ficha_pestanas`, `boton_amazon`, `ficha_preguntas`) y dos nuevas (`ficha_seccion`, `ficha_plegada`). La ficha de libro
  las usa y su HTML no cambia (28 fichas de muestra idénticas byte a byte).
- `render_author` / `render_publisher` con esas piezas, `main.bk.bk-perfil`:
  - Cabecera en la rejilla `bk-firma`: autor = foto redonda (iniciales si no hay), nombre, fechas, país, recuento, géneros;
    caja a la derecha con último/próximo libro, «Sus libros en Amazon» (tag, sponsored) y «Empieza aquí». Sello = portada
    de su libro más vendido (no hay logos en los datos), nombre, grupo, recuento, géneros, último libro y Amazon.
  - Pestañas como la ficha de libro (sustituyen «En esta página»).
  - A la vista: por dónde empezar, próximas/novedades (tarjeta del catálogo en fila deslizable en el móvil), todos sus
    libros (rejilla + paginador), sagas (carrusel de la ficha de libro, con insignia, nota y precio). Sello: además
    «Este sello en el catálogo» con autores con más libros (con recuento y enlace) y géneros y temas con recuento.
  - Plegados `bk-caja` (`<details>`, texto entero en el HTML): libros en orden de publicación, biografía, si te gusta,
    su obra en este catálogo + señales; sello: historia, colecciones, fuentes.
  - Preguntas en `bk-preguntas`; barra inferior `bk-fija` en el móvil (la crea el JS de siempre desde `.bk-compra`).
- `assets/ficha-perfil.css` (nuevo, solo autor y sello): no toco `ficha-libro.css` ni `reading-catalogue.js` para no
  cambiar su `?v=` ni una letra de las fichas de libro.
- `author_text_sections` → `author_text_parts`; `publisher_text_sections` → `publisher_text_parts`; fuera
  `publisher_toc` y `publisher_amazon_cta` (sin uso). `saga_shelves(full=)`.
- Auditores manuales `auditar_lector_autor.py` / `auditar_lector_editorial.py`: leen la cabecera, la biografía plegada y
  las secciones con clase. `tests/test_reading_author_texts.py` adaptado.

## Comprobado

- Guion antes/después (`C:/GIT/web-escritor/.ci/capturas-fichas/comparacion.md`, muestra real pintada con el builder de
  origin/main y con el nuevo): Rowling (p1 y p2), Anne Berest (1 libro), Sheila Masterson (1 libro, sin foto), Ivrea
  (p1 y p2), 3 Capibaras (2 libros), A Fin de Cuentos. Enlaces internos perdidos: 0. JSON-LD: idéntico en todas.
  h1 igual; h2: ninguno quitado (nuevo «Fuentes»). Amazon: 0 sin tag, 0 sin sponsored. Fichas de libro: 28/28 idénticas.
- Textos que ya no salen (relleno o rótulo cambiado): «Autores · Libros recomendados» / «Editoriales · Libros
  recomendados», «Ediciones ordenadas de la más reciente a la más antigua.», «Por fecha de salida prevista, de la más
  cercana a la más lejana.», el índice «En esta página: … Ediciones en España / Libros en orden / Todos sus libros /
  Preguntas frecuentes» (ahora pestañas), «Autores con más libros:» y «Géneros y temas de sus libros:» (ahora títulos sin
  dos puntos), «y 22 autores más.» (sin punto), «Buscar libros de X en Amazon» (ahora «Sus libros en Amazon»; lo otro
  queda en el aria-label).
- Navegador (Edge sin ventana, perfil temporal, cerrado por PID), 390 y 1366 px, Rowling, Anne Berest, Ivrea,
  3 Capibaras: 0 errores de consola (también antes), desplegables 3/3 y 1/1 abiertos, carrusel de sagas se mueve, barra
  inferior visible en el móvil con tag y sin tapar el final, 0 imágenes rotas, sin desborde horizontal.
  Capturas `antes-*` (web publicada) y `despues-*` en `C:/GIT/web-escritor/.ci/capturas-fichas/`.
- Tests: fichas de autor y sello (13 ficheros, 163 ok), lote relacionado (24 ficheros, 182 ok), puerta rápida de la norma,
  `test_builders_lf`, `test_scripts_sin_salida_al_importar`, los 16 contratos locales de `puerta_previa` (140 ok),
  `import-reading-sheet.py --check` OK.

## Fallos y pendientes

- `test_reading_author_split::test_retired_profiles_point_to_existing_heirs` falla en local por datos
  (consuelo-delgado), no por el pintado; no lo he tocado.
- `check-asset-versions.py` pasó de 10 min en local: lo cubre Actions (ficha-perfil.css es nuevo y no está en la lista).
- `puerta_previa`: 358 contratos, 343 delegados a Actions. CI de la PR sin seguir.
- La barra inferior dice «Comprar este libro» a los lectores de pantalla (lo pone `reading-catalogue.js`); cambiarlo
  obliga a subir su `?v=` en todo el sitio: a una PR que ya toque ese JS.
- `assets/guia-web.js`: los pasos `header.catalogue-author-hero` y `nav.catalogue-author-toc` ya no existen (la guía se
  los salta); al tocar la guía, apuntarlos a `header.catalogue-book-heading` y `nav.bk-pestanas`.
- Premios: no hay ese dato en los textos de autor; no se pinta caja.
- David: ver las capturas y decidir (portada del más vendido como imagen del sello, fila deslizable en el móvil).

## Remate p19 (27/12/2026)

Mismo árbol y PR (#3268, sigue **NO FUSIONAR**). Commit `a82d400d6eb`, más la unión de main (#3266, #3267) y de la rama de
#3269 (`cuantos-libros-son`, aún abierta) para conservar sus preguntas.

Hecho:
1. Próximas ediciones / novedades: fila deslizante también en escritorio (`.bk-fila`, columnas de 200 px; 44 % en el
   móvil), con la tarjeta del catálogo, su fecha y sus enlaces. «Libros de X» sigue en rejilla.
2. «Empieza aquí»: solo en la caja de la derecha; en «Por dónde empezar» la primera es una más de la lista (1, 2, 3).
3. Géneros y temas del sello: «Cómic y manga (52)».
4. Cabecera del sello: **la inicial** en el mismo recuadro que los autores sin foto (`publisher_initial`: «Editorial
   Ivrea» → I, «3 Capibaras» → 3). Elegida frente al abanico de tres portadas porque no parece ni un logo ni un libro
   concreto, es igual que la ficha de autor sin foto, se lee a 84 px en el móvil (tres portadas ahí son sellos de
   correos) y no carga imágenes en la cabecera. Las portadas ya salen justo debajo, en novedades. No hay logos con
   permiso en los datos.
5. Tarjeta (común a todo el catálogo): `card_author_links` mete del segundo autor en adelante, con su coma, en un bloque
   que salta entero a la línea oculta si no cabe. Antes salía «Hyuganatsu Minoji, Kur…» cortado a medias. El texto y los
   enlaces no cambian.
6. Móvil: recorrido de arriba abajo cada 250 px. Ningún botón de Amazon de la caja ni de la barra queda tapado por un
   flotante (0 casos en las 5 fichas). Los flotantes (?, chat, Telegram) sí tapan por un momento botones de
   **tarjetas** al pasar por la esquina, como en el resto del catálogo. Con la barra a la vista, ya suben por encima
   de ella (`ficha-libro.css`, `data-compra-fija`).
7. Sello con presentación propia: fuera la frase «X (sello independiente): N libros en este catálogo, según las
   fichas oficiales…». Sin texto propio, se queda. Sigue en la meta description.
8. `guia-web.js`: autor → `header.catalogue-book-heading` + `nav.bk-pestanas`; sello → `header.catalogue-book-heading`.
   Barra inferior: nombre accesible desde `data-barra` de `.bk-compra` (libro «Comprar este libro», autor/sello
   «Libros de X en Amazon»). Sin `data-barra`, se usa el texto del botón. Ya no hay nada fijo en el JS.
9. `author_saga_faq` (#3269) dentro de `ficha_preguntas`: Rowling da 1 «¿Cuántos libros son…?».

Comprobado:
- Muestra real pintada con el builder nuevo (`C:/GIT/web-escritor/.ci/capturas-fichas/html-final`). Edge sin
  ventana, perfil temporal, cerrado (PID comprobado muerto), 390 y 1366 px, Rowling, Anne Berest, Ivrea,
  3 Capibaras, A Fin de Cuentos: 0 errores de consola, 0 imágenes rotas, sin desborde, Amazon 0 sin tag. Filas: 1
  fila en todas (Rowling 7 libros, Ivrea 6, deslizan), con fecha y «Ver ficha». Autoría: 0 «· —» y nada cortado a
  medias a la vista (recorte revisado a ojo). Desplegables abiertos. Resultados en `pruebas-final.json`; capturas
  `final-*` en `C:/GIT/web-escritor/.ci/capturas-fichas/`.
- `test_guia_selectores_vivos` + `test_guia_indices_componente_comun`: 6 ok.
- Lote de 29 ficheros (fichas, tarjeta, accesibilidad, sagas y puerta rápida de la norma): 279 ok.
  `test_reading_publisher_pages` y `_texts`: 22 ok, con la plantilla prestada del checkout principal.
- `puerta_previa`: en verde (`check-runtime-scoping` pasó de 300 s: la cubre la CI). `import-reading-sheet --check` OK.
- Main rojo (run 52034729434, `test_reading_builder_robustez`): pasa en este árbol, empujado según la norma.

Pendiente:
- `test_reading_card_contract` (2) necesita la web construida: la cubre Actions. CI de la PR sin seguir.
- Cuando #3269 entre en main, la unión será trivial. Si cambia antes, se resuelve la línea de `faq` en `render_author`.
- David: ver capturas `final-*` y decidir si fusiona.
