# Páginas «Si te gustó X» (libros parecidos), piloto de 50 — 23/12/2026

Fila «Ideas SEO de GPT» de `.ci/PENDIENTES.md`. Rama `feat/libros-parecidos`.

## Qué había

- Relacionados de la ficha (`related_books`): carrusel de 6 por categorías ponderadas por rareza, refuerzo recíproco y
  «también compraron». Excluyen otras ediciones (`same_work_as`: la colección entre paréntesis no separa obras, el
  número sí). No se ha tocado.
- Géneros (#2585): la página de género es el catálogo con el género marcado. No se ha tocado.
- `seo_grupos` / D4 (#2727): grupos por obra con control estable (cubos 0-19). Páginas de saga (#2732) y sellos finos
  marcan el patrón: mínimo para existir, `noindex,follow` y fuera del sitemap si no hay contenido.

## Qué se ha hecho

- `scripts/build-reading-catalogue.py`, bloque «Páginas Si te gustó X»:
  - `parecido_motivo`: un parecido fiable comparte un **género de Amazon** (`reading-amazon-rutas.json`: tipo de
    libro, primer nivel y género; en Infantil y juvenil el primer nivel es el tramo y no cuenta) y, además, la
    **misma franja** (tramo de edad o adultos), el **mismo autor** o la **misma saga**. Mismo idioma.
  - `parecidos_de`: hasta 12, sin otras ediciones (`same_work_as` y el registro de obras), como mucho 4 del mismo
    autor o saga y 2 de cada otro autor o saga. Orden: más géneros compartidos, con sinopsis, categorías en común por
    rareza, título, id.
  - `parecidos_piloto`: `PARECIDOS_FASE = 50` fichas, ya a la venta, con al menos 6 parecidos, en orden fijo por hash
    de la obra (`PARECIDOS_SAL`), **nunca del control** de `seo_grupos`; una página por obra.
  - `parecidos_indexable` (umbral de calidad): ≥ 6 parecidos, ≥ 4 de otra autoría y otra saga, ≥ 4 con sinopsis. Si
    no lo pasa: `noindex,follow`, y en el registro `sitemap: false` y `searchIndex: false`.
  - URL fija `/recomendaciones/parecidos/<slug de la ficha>/`. Página con la plantilla de saga (migas, cabecera,
    lista `_book_items` con el motivo por libro, enlace de vuelta a la ficha), texto corto con los datos, JSON-LD
    CollectionPage + ItemList + BreadcrumbList.
  - Ficha: un único enlace «Si te gustó «X»: N libros parecidos» con la clase de «Más del autor». Solo en las 50.
  - Una ficha que sale del piloto deja una página noindex que vuelve a su ficha.
- `publish-reading-refresh.py` (rutas permitidas) y `ci_content_lane.py`: añaden `recomendaciones/parecidos/`.
- `tests/test_paginas_parecidos.py` (8 tests): URL fija y publicable, regla de parecido escrita a mano, franja,
  umbral de 6, piloto sin control y con fase, umbral de calidad → noindex, sitemap y registro, ItemList = HTML.

## Verificado (local)

- Catálogo real (26.039 publicados, 14.136 con género de Amazon): piloto de 50 en 3,7 s; 48 indexables y 2 noindex;
  49 con 12 parecidos y 1 con 9; 567 por franja y 30 por autor. Las muestras revisadas tienen sentido: Divergente 2,
  Orgullo y prejuicio, Cosamala.
- `tests/test_paginas_parecidos.py` 8/8; los tests previos al push (reparar_en_origen, cobertura, gh_listas,
  git_rutas_nul) y `test_paginas_saga` 61/61; publish_paths, registro_idempotente y publisher_thin 12/12.
- `puerta_previa --lista`: 136 contratos (más de 50); según la norma no se corren en local y los cubre Actions.
  `test-ci-content-lane.py` y `test_reading_related_books.py` pasaron de 10 min en local y se cortaron: los cubre Actions.

## Pendiente

- Ver en main (QA tras despliegue) las 50 URL y el enlace en sus fichas; después, medir en GSC y decidir si se sube
  `PARECIDOS_FASE`.
- Límite conocido: 11.900 publicados no tienen ruta de Amazon y no pueden tener página. Un caso raro: un estuche que
  contiene la propia obra puede salir como parecido (Jane Austen).
- Fallo de proceso: `wt.py nuevo` tardó más de 20 min con el disco cargado (3 trabajadores) y dejó el worktree a
  medias. Lo arreglé con `git checkout --ignore-skip-worktree-bits HEAD -- scripts tests …`. MSYS cambió los patrones
  de `sparse-checkout set` (`/scripts/` pasó a `C:/Program Files/Git/scripts/`): hay que exportar `MSYS2_ARG_CONV_EXCL`.
