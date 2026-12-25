# Revisión como lector de las fichas de editorial — 2026-12-25

Rama `agent/lector-editorial` (desde origin/main 1a6aa6c3501). Sin navegador. Sin cambios en `data/`: hay una carga publicando.

## Guion

`scripts/auditar_lector_editorial.py` (hermano de `auditar_lector_autor.py`, #3050):

- sin argumentos: solo datos (10 s);
- `--render DIR`: pinta la página 1 de cada ficha y el índice con las funciones del builder (846 fichas, unos 18 min en local) y audita el HTML;
- `--html DIR`: audita lo que ya está pintado.

Las clases que mira son: grafía duplicada (publisher_key), sello genérico, plataforma de autoedición, distribuidor o tienda, sello que es su autor (o autoría corporativa como aviso), sello con solo libros autopublicados, libros de otro sello, web oficial de otra empresa (se aceptan la del grupo y la que lleva el sello en la ruta), texto propio cortado, en inglés, con restos de plantilla o que habla de otra editorial, sellos con 5 o más libros y sin ficha, orden de los libros por sección, enlaces vacíos o rotos (a libro o a sello), Amazon sin tag, `_blank` sin noopener, JSON-LD inválido o distinto del h1, hasPart frente a tarjetas, y enlaces del índice.

## Resultado (846 fichas, datos de main del 25/12)

- HTML: **0 fallos** en orden, enlaces, JSON-LD, h1, tarjetas e índice.
- Sellos con ≥5 libros y sin ficha: 220. Entre ellos hay plataformas (Lulu 612, Legare Street Press 523, Independently Published 126), grupos como «Penguin Random House Grupo Editorial» (302) y «PRH Grupo Editorial» (26), «Editorial» (68, lo lleva limpieza-1225) y sellos reales: Devir 83, Ediciones Olejnik 77, Edebé 71, Pika 45, Ediciones Usborne 39, Auzou 29, El Viejo Topo 20…
- Plataforma de autoedición con ficha: 9 (autoedicion, bod-books-on-demand, bubok-publishing, caligrama, exlibric, grupo-editorial-circulo-rojo, letrame, punto-rojo-libros, universo-de-letras). Con solo libros autopublicados: 11 (las anteriores más editorial-autografia y editorial-runaris).
- Sello que firma como autor (autoría corporativa, aviso): 13 (DK, Salvat, Susaeta, RBA Coleccionables, Combel…).
- Grafía duplicada, genérico, distribuidor, libros de otro sello, web de otra empresa y texto: 0, una vez afinadas las reglas.

## Lectura de 40 fichas (20 grandes y 20 de 2 o 3 libros)

Clases que se ven al leer y que el guion no cubría:

1. **Grupo con la ruta «Sello · Grupo»**: «Pertenece a Alfaguara · Penguin Random House Grupo Editorial» (15 sellos del directorio: Alfaguara, Grijalbo, Roca, Plaza & Janés, Ediciones B, Suma, Runas…). → Arreglado.
2. **Siglas mal capitalizadas**: «A&v Publishing», «Editorial Ultramarina C&d», «Col&col Ediciones», «J.m. Bosch Editor», «C.e. Adams». → Arreglado para las altas nuevas.
3. Penguin Bolsillo: el texto dice «comercializadas bajo esta denominación en España desde 2026». Es dudoso y va a la lista.

## Arreglos en origen (cada uno con una prueba que falla sin él)

- `reading_catalogue_publishers.catalogue_publisher`: no crea ficha si el nombre es solo de oficio («Ediciones», «Editores», «Publishing», «Libros») o es una marca de autoedición («Autoedición», «Edición de autor», «Independently Published»). Las empresas de autoedición (Letrame) siguen entrando. Prueba: `test_nombre_solo_de_oficio_o_de_autoedicion_no_crea_ficha`, con 8 subcasos que fallan sin el arreglo.
- `reading_catalogue_publishers.display_name`: mantiene en mayúscula las siglas con «&» o con puntos. Prueba: `test_siglas_con_ampersand_o_puntos_conservan_mayusculas`.
- `build-reading-catalogue.directory_group`: el grupo de un sello del directorio es el último tramo de «Sello · Grupo». Cambia el texto de 15 fichas y del filtro de grupos del índice, no el aspecto. Prueba: `tests/test_editorial_grupo_directorio.py`.

## Verificado en local

- Pasan las pruebas nuevas y las de `test_reading_catalogue_publishers`, `test_reading_intake_pipeline`, `test_reading_publisher_card`, `test_reading_publisher_thin`, `test_reading_quarantine`, `test_indices_componente_comun`, `test_reading_author_pages` y las cuatro de «antes de cada push».
- `import-reading-sheet.py --check`: OK.
- Fallan en local solo porque falta HTML generado (los cubre Actions): `test_reading_publisher_pages`, 2 de `test_reading_publisher_texts`, `test-ics-required-event-fields`, `test-reading-card-title-integrity` y `test-reading-amazon-primary-destination-parity`. `test-reading-catalogue.py` no se corre en local por norma.

## Pendiente / para David (lo dudoso)

1. ¿Deben tener ficha de editorial las empresas de autoedición (Letrame, Círculo Rojo, Caligrama, Bubok, BoD, ExLibric, Punto Rojo, Universo de Letras, Autografía, Letra Minúscula)? Hoy sí la tienen. La ficha «autoedicion» («Autoedición», con ISBN 978-84-09 de varios autores) habría que retirarla de `data/reading-publishers.json` cuando acabe la carga. La regla nueva solo impide que se vuelva a crear.
2. Los datos ya guardados con siglas mal escritas (A&v, C&d, Col&col, Kabo&bero, J.m., C.e.) necesitan renormalizarse en `data/`, después de la carga y sin pisar limpieza-1225, que trata la razón social.
3. Sellos reales con muchos libros y sin ficha (Devir, Olejnik, Edebé, Pika, Usborne, Auzou, El Viejo Topo…): su alta queda en espera en `note('editoriales')`. Hay que decidir si se crean.
4. Libros con el grupo como editorial («Penguin Random House Grupo Editorial», 302): ¿se resuelven al sello real?
5. Revisar el texto de Penguin Bolsillo («desde 2026») y el de «Asociación Cultural y Científica Iberoamericana» (¿el sello es Límbica Ediciones?).
