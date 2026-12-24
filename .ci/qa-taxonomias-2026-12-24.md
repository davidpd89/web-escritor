# QA de autores, editoriales, sagas, categorías, novedades, listas y premios · 2026-12-24

Prueba contra https://davidportodiaz.com (publicada), con Playwright de Python en modo oculto: un solo Chromium y una
pestaña cada vez, cerrado al acabar. Rama `qa/taxonomias-2412`.

## Qué se probó
- Páginas (a 390 px táctil, con contenido, duplicados, enlaces, consola, accesibilidad básica):
  - índices: `/recomendaciones/autores/` (85 páginas), `/recomendaciones/editoriales/`, `/editoriales/`,
    `/recomendaciones/categorias/` y `/recomendaciones/`;
  - 16 autores (incluida una `/pagina/2/`), 16 sellos de `/recomendaciones/editoriales/`, 15 fichas de
    `/editoriales/` (manuscritos), las 23 sagas, 18 categorías (8 grandes y 10 subcategorías), novedades de la
    semana, las listas (portal fantasy, magia con coste, Kindle, audiolibros y `/libros/`) y `/premios`.
- Maquetación en 14 páginas representativas y 8 formatos: 320, 360 y 390 px táctiles, 768 táctil, 1024, 1366, 1920 y
  390 px con el texto al 200 %. Medido: desbordamiento horizontal, elementos que salen de la pantalla y objetivos
  táctiles por debajo de 24 × 24 px en móvil.
- Enlaces: 2133 enlaces internos únicos de esas páginas, todos con 200.
- Géneros retirados (`config/generos-retirados.json`): las 41 URL antiguas dan **301** al destino correcto (categoría,
  o catálogo si está vacío); los destinos dan 200; ningún enlace interno rastreado apunta a `/recomendaciones/generos/`.
- Buscadores: el de autores, el de sellos y el de `/editoriales/` filtran bien (autores: 111 → 7 elementos con «zweig»).
- Índices completos: los índices de autores enlazan 4050 de los 4052 autores del sitemap (faltan
  `varios-autores-c29b9f46` y `creditos-fotos`, que no son autores reales); sellos y `/editoriales/`, completos.
- Homogeneidad: cada etiqueta de categoría tiene el mismo nombre en todas las páginas rastreadas (52 comparadas).

## Fallo encontrado y arreglado
- **Sellos con libros repetidos** (comprobado dos veces, en origin/main y sin PR abierta que lo tocara): en 15 de 16
  fichas de sello, los libros de «Próximos lanzamientos» y «Novedades de los últimos 90 días» volvían a salir en
  «Libros de X en el catálogo» (Lastura: 3 de sus 4 libros, dos veces; Temas de Hoy: 12). La ficha de autor ya no
  repetía.
  - Arreglo en origen (`scripts/build-reading-catalogue.py`, `render_publisher`), para todos los sellos: como en la
    ficha de autor, la secuencia paginada es próximos + novedades + el resto, y la rejilla de abajo no repite lo de
    arriba. Si un sello solo tiene novedades, la rejilla deja una frase en vez de quedar vacía (el índice «En esta
    página» sigue teniendo destino).
  - Prueba: `tests/test_reading_publisher_pages.py::test_ningun_libro_se_repite_en_la_ficha` (5, 8 y 68 libros;
    ningún id repetido en una página y cada libro sale una vez en el conjunto de páginas). Falla sin el arreglo y pasa
    con él. Suite de sellos: 45 pruebas en verde.

## Sin fallos
Ningún desbordamiento ni elemento fuera de pantalla en los 8 formatos; ningún error de consola; todas las imágenes
con `alt`; ningún enlace o botón sin nombre; ningún objetivo táctil pequeño en móvil; paginación con enlaces vivos.

## Para David (diseño: no se ha tocado)
Capturas en `.ci/qa-taxonomias-capturas-2026-12-24/`.
1. **Tres formatos de libro distintos**: catálogo, autores y sellos usan la tarjeta común (`tarjeta-autor-390.jpg`);
   sagas, categorías y novedades de la semana, la lista antigua (`lista-saga-390.jpg`, `lista-categoria-390.jpg`);
   las selecciones (magia con coste, portal fantasy), otra propia (`lista-seleccion-390.jpg`). ¿Pasar todas a la
   tarjeta común, como se hizo con autores el 23/12?
2. **Textos de botón distintos** por esa misma razón: la tarjeta dice «Tapa blanda en Amazon ↗» (a veces con precio)
   y la lista dice «Comprar en Amazon ↗» o «Tapa blanda en Amazon ↗» según el bloque.
3. **Nombres de categoría en el índice**: `/recomendaciones/categorias/` usa títulos largos («Libros de historia»,
   «Novela histórica», «Manga en español») y las etiquetas de las tarjetas, los cortos («Historia», «Histórica»,
   «Manga») (`indice-categorias-390.jpg`). Parece buscado para SEO; ¿unificar?
4. **No hay índice de sagas**: `/recomendaciones/sagas/` da 404 aunque hay 23 sagas (nada enlaza a esa URL, así que
   no es un enlace roto). ¿Crear un índice?
5. El índice de categorías no tiene buscador (68 entradas); los de autores y sellos sí.

## Pendiente
- **Sin empujar** (norma: main rojo): el último run completado de «Contratos en main tras fusionar» (51619014536)
  falla en `tests/test_amazon_autores.py::Bucle::test_sin_fichas_solo_listados_y_autores`, y también falla en la
  cabeza de origin/main (646396b0). Lo arregla la PR abierta #2935. Commit local en la rama `qa/taxonomias-2412`
  (worktree `.worktrees/qa-taxonomias`): cuando main esté verde, `git push -u origin qa/taxonomias-2412`, `gh pr create`
  y `gh pr merge --auto --squash`. Puerta previa local (16 contratos): salida 0.
- CI de la PR y comprobación en producción tras desplegar (que ninguna ficha de sello repita libros).
- No se probaron todas las páginas de cada tipo, sino la muestra de arriba (semilla fija 2412).
