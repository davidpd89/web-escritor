# 0014 — El número de saga es el declarado, nunca el puesto en nuestro catálogo

Estado: Aceptada
Fecha: 2026-12-29

(El 0013 lo usa la rama `ci/puerta-contratos-por-diff`.)

## Contexto

La ficha de «Witch Watch 22» decía que el 21 era el primer libro de la saga y el 22 el segundo, y el perfil del autor
aconsejaba empezar por el 21. El catálogo ya sabía el número real; el fallo estaba en el texto del autor, que una IA
escribe viendo solo los libros que tenemos, y en varias funciones que tomaban el puesto en esa lista por el número.

Medido el 29/12/2026 sobre 45.592 libros publicados:

- 1.922 series en español; 502 sin su libro 1 y 356 con el 1 pero con huecos.
- 4.446 fichas toman la saga del texto del autor; 182 publicaban un número distinto del real.
- 126 autores con un tomo posterior al primero como primera recomendación (en 44 el libro 1 sí estaba en el catálogo).

## Alternativas

1. **No hacer nada.** Coste cero; el error crece con cada serie que entra a medias.
2. **Corregir a mano los textos afectados.** Arregla lo de hoy y vuelve con el siguiente tomo suelto.
3. **Tablas propias de obras, ediciones y sagas**, como Open Library (obra y edición separadas). Es el modelo más
   completo, pero obliga a rehacer la carga, el generador y los contratos, y a mantener una bibliografía que hoy no
   tiene fuente gratuita fiable en español.
4. **Contrastar lo que ya hay.** `edition_key` ya agrupa ediciones de una obra y `saga_amazon` ya trae el número.

## Decisión

La 4. `scripts/coherencia_sagas.py` es el único sitio que contrasta el texto de un autor con lo que el catálogo declara:

| Concepto | De dónde sale |
|---|---|
| Obra | `edition_key(título)`: las ediciones, formatos e ISBN de una obra comparten clave |
| Saga | Nombre normalizado de la serie; las colecciones de editorial no cuentan |
| Número real | El título si nombra la serie con número; si no, Amazon; si no, lo que se deduce entre números conocidos; si no, nada |
| Puesto en el catálogo | Solo sirve para ordenar. No se publica como número |
| Cobertura | La página dice qué números faltan «en esta lista»; no se afirma que una saga esté completa |

Se aplica en dos momentos: al redactar o revisar el texto de un autor (`validate`, `weak_parts`) y al construir la web
(`author_own`). Los textos guardados no se reescriben: se corrigen al publicarse, y cuando entra el libro 1 la ficha lo
enlaza sin volver a gastar IA. Lo ya verificado se reutiliza porque ni `VERSION` ni la identidad del autor cambian.

### Obras sin ficha

Una obra que no tenemos se nombra solo si consta en la lista contrastada del autor, sin enlace y diciendo que todavía no
tiene ficha. Si no consta el título, se dice «Libro 1 de la saga».

### Páginas de saga

Se mantiene la regla actual (tres tomos o más). No se crean páginas para sagas con menos ni se rellenan huecos con obras
sin ficha: serían páginas casi vacías. Ampliarlas a la bibliografía completa pide una fuente contrastada por saga; hoy
Amazon da el total de libros pero no los títulos que faltan.

## Motivo

Arregla todas las sagas a la vez, no cambia ninguna URL ni el formato de los datos y se corrige solo cuando el catálogo crece.

## Consecuencias

- Algunas fichas dejan de decir un número: cuando no consta, se calla.
- Si Amazon numera mal una entrega y el título no lo contradice, el error se hereda.
- Una serie numerada aparte por edición («Harry Potter, edición ilustrada») enlaza al libro 1 de la obra en otra edición.

## Control automático

`tests/test_coherencia_sagas.py`, `tests/test_orden_sagas.py` y la lección `puesto-en-catalogo-no-es-numero-de-saga`.

## Fuentes

- https://openlibrary.org/dev/docs/api/books
- https://github.com/internetarchive/openlibrary/blob/master/docs/core/database.md
- https://www.goodreads.com/series/311757-witch-watch
- https://milkywayediciones.com/products/witch-watch-vol-1
