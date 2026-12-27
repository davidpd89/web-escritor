# «Libros para escribir mejor» en las herramientas de escritura (27/12/2026, encargo portodiaz__p18)

Rama `porto/libros-escribir`. La PR lleva «NO FUSIONAR: falta que David vea las capturas» y no tiene auto-merge.

## Cambios
- `data/libros-para-escribir.json`: 23 libros (título, autor, ASIN, ISBN-13, herramientas, frase de para qué te vale), tag `davidporto-21`.
- `scripts/build-libros-escribir.py`: un solo generador que pinta 3 o 4 libros por herramienta al final de `<main>`, debajo de la
  herramienta y antes de la nota «Invitar a un café». Reutiliza `.tool-next`, `.id-cards`/`.id-card`, `.text-action` y el aviso
  `.affiliate-disclosure` de las listas, que ya existen: sin CSS ni JS nuevos. Enlaces `amazon.es/dp/<ASIN>?tag=davidporto-21`,
  `rel="sponsored nofollow noopener noreferrer"`, `target="_blank"`, `data-gc="escribir-<herramienta>"`. Con `--check` comprueba que
  las páginas están al día.
- 14 herramientas: diálogo, convenciones de diálogo, personajes, nombres, repeticiones, legibilidad, manuscrito, limpiador, variedad
  léxica, distribución de POV, contador, voz alta, metadatos, kit de prensa. He añadido «Convenciones de diálogo» porque también es de
  diálogo (el informe de monetización hablaba de 14). Ninguna de web ni de lectores.
- `tests/test_libros_escribir.py`: tag, rel, data-gc, 3 o 4 libros, bloque debajo de la herramienta y antes de la nota de apoyo, que
  cada herramienta de la lista tenga su bloque y que las de web y lectores no lo tengan, y que el generador esté al día.

## Comprobación de libros (Amazon.es, una petición cada 20 s, con curl, sin captcha)
Se comprobó que cada ficha existe, que es ese libro, que está en español y que se puede comprar. Del catálogo: Colomer, Cassany (Describir el
escribir), El arte de escribir ficción (Alba), Dillard, Cameron, Segovia, Palabros, Código Editorial (Rosal). Clásicos: King, McKee
(El guión, El diálogo, El personaje), Vargas Llosa, Snyder, Goldberg, RAE (Libro de estilo), Martínez de Sousa, Wood, Brande
(Círculo de Tiza), Cassany (La cocina de la escritura), Lodge, Vogler, Grijelmo.
Descartados: Kiko Amat *La Tarea* (preventa, 20/01/2027), Gordoa (envío en 6-7 meses), Syd Field (sin disponibilidad, idioma mal
puesto), Lamott y Fundéu (solo encontré ASIN B0 sin disponibilidad de papel), Kleon *Muestra tu trabajo* (no salió en español).

## Verificaciones
- `pytest tests/test_libros_escribir.py`: 24 aprobados. Tests rápidos de la norma: 62 aprobados. host-boundaries, return-journey,
  canonical-metamorphic, form-error-aria, salida_qa_js y gpt_modo: aprobados.
- Navegador (Playwright Chromium headless, servidor estático propio :8791, ya cerrado): las 14 herramientas a 390 y 1366 px tienen
  el bloque con 3-4 libros, debajo de la herramienta, sin desborde horizontal (scrollWidth = ancho) y sin errores JS. Cada herramienta
  responde a su uso (texto pegado y enviado; personajes añadiendo dos nombres; kit de prensa con sus campos obligatorios).
- Capturas: `C:/GIT/web-escritor/.ci/capturas-herramientas/` (bloque de cada herramienta a los dos anchos y página entera de
  diálogo, contador y kit de prensa). En las capturas del bloque a 390 px, la cabecera fija aparece encima: es efecto de la captura.

## Fallos y pendientes
- **GoatCounter no cuenta estos clics hoy**: las herramientas no cargan `script.js` y su CSP lleva `connect-src 'none'` (por
  privacidad). El `data-gc` ya está puesto; contarlo obliga a abrir la CSP de las herramientas, y eso lo decide David.
- Falta un ID de seguimiento propio de Amazon para «herramientas» (lo crea David en su panel); hoy se usa el tag general.
- ChatGPT (Edge 9263) estaba caído: no lo arranqué. La lista salió del catálogo y de búsquedas en Amazon. Las 23 frases las escribí yo,
  a partir del título y el subtítulo comprobados: conviene que David las lea.
- Main está rojo por un contrato que no tiene que ver con esto (`test_reading_builder_robustez`; también falla en local sobre
  c1e750791a3). Está apuntado en `.ci/pendientes/actions/2026-12-27-main-rojo-...`. Los contratos que miran el árbol publicado
  entero (support-nav, aria-live y backslash) quedan para Actions: en local construyen el catálogo.

## Remate (27/12/2026, encargo portodiaz__p20; retomado tras un atasco de la primera ejecución, que no había dejado cambios)
Mismo árbol, rama y PR (#3276). Sigue con «NO FUSIONAR» hasta que David vea las capturas `final-`.

### Cambios
- **Portadas**: solo van libros con portada propia en el almacén del catálogo (rutas `/assets/reading-covers/isbn-…`, que
  `reading_cover_store.apply_to_dist` cambia por la URL del almacén al publicar). Ninguna se enlaza a Amazon ni se recorta.
  De los 23 libros, 8 tienen portada: Segovia, *El arte de escribir ficción*, Colomer, *Palabros*, Cassany (*Describir el escribir*),
  Rosal, Cameron y Dillard. Los otros 15 no están en el catálogo ni con otro ISBN de la misma obra (buscado por autor y título en
  `data/reading-catalogue/libros`): pasan a `sin_portada` en el JSON, con su comprobación guardada. Cada herramienta lleva 3 o 4 de
  los 8, con orden propio (`herramientas` es ahora `{herramienta: [ids]}`).
- **Tarjeta como la fila de la ficha**: portada, título (sans, negrita), autor, frase corta (55-68 caracteres, reescritas a partir de
  las de p18), estrellas y nota, precio, y botón azul «Comprar en Amazon ↗» como el de las tarjetas del catálogo. Portada, título y
  botón enlazan a Amazon con el tag, `rel` sponsored y `data-gc`.
- **Nota y precio**: foto fechada guardada en el JSON (`amazon`: precio, fecha, nota, valoraciones); `--actualizar` la refresca
  desde el catálogo y `assets/reading-market.json`. No se leen en cada construcción porque cambian cada noche y el `--check` del
  generador pondría main en rojo. El aviso de afiliados dice «Precios y valoraciones de Amazon.es consultados el 26/12/2026».
  Cameron no tiene nota en el mercado: sale sin estrellas.
- **Móvil**: fila deslizable en horizontal (scroll-snap, sin JS). El bloque mide unos 720-735 px de alto a 390 px (antes, dos pantallas).
- **CSS**: hoja propia `assets/libros-escribir.css`, **3.676 bytes (1.312 en gzip)**, solo en las 14 herramientas. No cargan
  `reading-catalogue.css` (108 KB) ni `ficha-libro.css` (21 KB). HTML añadido por página respecto a p18: personajes +2.758 B (+300 B gzip),
  manuscrito (4 libros) +4.184 B (+406 B gzip), repeticiones +2.661 B (+265 B gzip). Portadas con `loading="lazy"` y `srcset` 320w.
- **CSP**: el generador añade `img-src 'self'` a las herramientas que no lo tenían (8 de 14). Sin esa directiva, `apply_to_dist` no
  tendría dónde añadir el host del almacén y el navegador bloquearía las portadas.
- Tests (`tests/test_libros_escribir.py`): portada del almacén con su versión 320, img sin Amazon, botón «Comprar en Amazon», hoja
  propia sin el CSS del catálogo, `img-src 'self'` en la CSP, 3-4 libros por herramienta y frase de 75 caracteres como mucho.

### Verificaciones
- `pytest tests/test_libros_escribir.py`: 25 aprobados. Tests rápidos de la norma más `test_reading_cover_store`: 109 aprobados.
  `test_un_solo_azul`, `test_html_eventos`, `test_builders_lf`, `test_scripts_sin_salida_al_importar` y `test_check_js_lint_qa`: aprobados.
- Navegador (Playwright Chromium headless, servidor propio en hilo, cerrado; portadas servidas desde el almacén público):
  **14 herramientas × 390 y 1366 px: 28/28 OK**. Comprobado en cada una: 3-4 libros en una sola fila, portadas cargadas y sin recortar
  (proporción natural), sin desborde de página, botón azul de 44-46 px y sin mayúsculas, ninguna hoja del catálogo cargada y sin errores
  ni 404 propios. A 390 px la fila se desliza (421-559 px de contenido en 370 px).
  Fallo encontrado y arreglado: los `.sr-only` del título y la nota escapaban del recorte de la fila y daban 413 px de ancho a 390;
  se arregla con `position:relative` en cada libro.
- Capturas `C:/GIT/web-escritor/.ci/capturas-herramientas/final-{personajes,repeticiones,manuscrito}-{390,1366}.png`: con el foco
  quitado (sin «Saltar al contenido») y desplazadas por debajo de la cabecera fija.

### Fallos y pendientes
- `puerta_previa.py` (31 contratos) superó los 600 s y se cortó sin dar resultado. Pasé a mano los contratos que puede tocar el diff
  (arriba). `test_titulos_un_solo_h1` y los que recorren el árbol publicado necesitan construir el catálogo: quedan para Actions.
- En local, `/recomendaciones/page-order/143.js` da 404 (generado que no está en el checkout parcial): no tiene que ver con esto.
- La foto de nota y precio hay que refrescarla con `--actualizar` (la regla D4 enseña notas de 30 días o menos). Pendiente decidir
  si lo hace la carga nocturna.
- Siguen los de p18: GoatCounter no cuenta estos clics (CSP `connect-src 'none'`) y falta un tag propio de herramientas.
- Si David quiere más de 8 libros, hay que traer al catálogo (con portada) algunos de `sin_portada`.

## Remate 2 (27/12/2026): 6 libros por herramienta, solo bien valorados, nota y precio alineados
Mismo árbol, rama y PR (#3276). Sigue con «NO FUSIONAR»: lo decide David con las capturas `final2-`.

### Cambios
- `git merge origin/main` (trae la guarda de #3282).
- **Rojo de «Contratos de lo tocado» (run 52053186051)**: `actualizar()` llamaba `libro` a las entradas del bloque y
  `test_reading_book_fields_writers` las tomaba por fichas del catálogo. Variable renombrada a `entrada`; ni BOOK_FIELDS ni
  la lista de excepciones cambian.
- **6 libros por herramienta** (antes 3-4; el generador admite 5-6). 10 libros, todos con portada propia en el almacén y
  comprobados hoy en Amazon.es con curl (una petición cada 20 s, sin captcha): ISBN-13 en la ficha, título, autor, español,
  se puede comprar, nota, opiniones y precio (el que se paga, con el 5 % ya descontado):
  Segovia (4,8 · 50 · 25,50 €), Cameron (4,5 · 154 · 19,85 €; antes salía sin nota), Borges *El aprendizaje del escritor*
  (4,5 · 362 · 17,95 €), Vargas Llosa *La verdad de las mentiras* (4,5 · 137 · 19,85 €), Woolf *Un cuarto propio*
  (4,6 · 195 · 18,91 €), Bukowski *La enfermedad de escribir* (4,5 · 93 · 12,25 €), Ferrante *La frantumaglia*
  (4,7 · 22 · 23,66 €), Muñoz Molina *El verano de Cervantes* (4,3 · 242 · 12,30 €), Vilarroya *Somos lo que nos contamos*
  (4,4 · 31 · 20,80 €), Marina *Teoría de la inteligencia creadora* (4,6 · 21 · 16,05 €).
- **Fuera por nota u opiniones** (a `descartados_por_nota` en el JSON, con el motivo): *El arte de escribir ficción* (3,4 · 3),
  Colomer (3,9 · 17), *Palabros* (4,6 · 7), Cassany *Describir el escribir* (3,9 · 30), Rosal (4,4 · 3), Dillard (5,0 · 2).
  Descartados al buscar: Ernaux *La escritura como un cuchillo* (papel sin venta directa de Amazon), Orwell *Recuerdos de una
  librería* y Albalat *El arte de escribir en 20 lecciones* (sin opiniones), Etxebarria (manual de escritura terapéutica).
- **Nota y precio a la misma altura**: nota (o precio si no hay nota), precio y botón van al pie de la tarjeta
  (`margin-top:auto`); todas las tarjetas de la fila miden lo mismo. CSS `?v=2`, 3.924 bytes. Paleta, tipografía y tamaños, igual.
- Las 8 frases nuevas (62-65 caracteres) las redacté yo a partir de título y subtítulo comprobados: ChatGPT (Edge 9263) no
  respondía y la norma prohíbe tocar ese Edge. Conviene que David las lea.
- Test nuevo `test_solo_libros_bien_valorados` (≥20 opiniones, nota ≥4, precio y fecha); los de cantidad pasan a 5-6.

### Verificaciones
- `test_libros_escribir.py` + `test_reading_book_fields_writers.py` + los 4 rápidos de la norma: 91 aprobados.
  `test_un_solo_azul`, `test_html_eventos`, `test_builders_lf`, `test_scripts_sin_salida_al_importar`, `test_salida_qa_js`,
  `test_gpt_modo`, `test-form-error-aria-association`, `test-perf-font-face-sitewide`: aprobados. `--check` del generador: al día.
- Navegador (Playwright Chromium headless, servidor propio en hilo, ya cerrados; portadas reescritas al almacén como al publicar):
  **14 herramientas × 390 y 1366 px: 28/28 OK**. A 1366 px se ven los 6 libros enteros sin desplazar (fila de 1.004 px en 1.257);
  nota, precio y botón con el mismo `top` en las 6 tarjetas aunque 3-5 títulos ocupen dos líneas; sin portadas rotas, sin
  desborde de página, sin errores ni 404 propios, sin hojas del catálogo. A 390 px la fila se desliza (835 px en 370).
- Capturas: `C:/GIT/web-escritor/.ci/capturas-herramientas/final2-{personajes,repeticiones,manuscrito}-{390,1366}.png`.

### Pendiente
- Que David vea las capturas y decida la fusión (no tiene auto-merge).
- Los contratos que construyen el catálogo o recorren el árbol publicado quedan para Actions (no se construyó la web en local).
- Siguen los de antes: refrescar nota y precio con `--actualizar` (o en la carga nocturna), GoatCounter y tag propio.
