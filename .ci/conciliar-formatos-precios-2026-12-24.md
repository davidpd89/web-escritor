# Conciliar `.ci/pendientes/formatos-precios/` con el estado real (24/12/2026)

Tarea del jefe del 24/12. Base: origin/main `8b3e0bd`. Se revisaron 30 filas: **12 cerradas** (fichero borrado), **6 fusionadas** en otra fila y **12 abiertas** con una línea de estado del 24/12. Las otras secciones no se han tocado. Cada prueba sale de `data/` de main, de producción (curl a https://davidportodiaz.com), de PR fusionadas o de logs locales.

Decisiones de David aplicadas (23/12): carrusel de portadas por formato y botón «Añadir a la cesta», NO (cerradas como descartadas por David). Valoración de Amazon en todas las tarjetas, ediciones especiales y portada del formato al filtrar, SÍ (ya no esperan a David).

## Tabla

| Fila | Resultado | Prueba |
|---|---|---|
| 17-001 audiolibro a precio de socio | cerrada | `tests/test_audiolibro_precio_publico_y_formatos.py` en main; la ficha de producción de «Días en blanco» da 15,48 € (precio público) |
| 17-002 otra edición en papel no buscada | cerrada | relleno `metodo` en main; medido 23/12: 385 de los 681 buscados desde el 15/12 (`.ci/prices-report-formatos-2026-12-23.md`) |
| 17-003 medir los 681 tras la fusión | cerrada | medido 23/12: 23 de los 681 con las dos tapas con precio (el 17/12 eran 0); en el catálogo, 157 → 314 con las dos tapas |
| 17-004 DAVID «Días en blanco» | cerrada | producción: `/recomendaciones/libros/dias-en-blanco-poesia-completa-obras-diversas-9788401043116/` sale con 15,48 € |
| 17-005 afiliación de la caja de formatos | cerrada | en esa ficha de producción, los 8 enlaces a amazon.es llevan `tag=davidporto-21` (0 sin tag) |
| 21 botón «Añadir a la cesta» | cerrada (descartada por David 23/12) | decisión de David |
| 21 mini carrusel de portadas por formato | cerrada (descartada por David 23/12) | decisión de David; la portada del formato al filtrar sigue en su fila |
| 21 revisar prices-report formato_ajeno/precio_raro | cerrada | revisado 23/12 (run 51287535531), 0 falsos positivos; el informe está en main |
| 22 tarjetas iguales | cerrada | #2779 desplegada; medido en producción el 23/12 (913 px / 840 px) |
| 21 orden de saga desde la ficha | cerrada | 19 `saga_amazon` en data/ de main; en producción, «El caballero del alba (Magic Tree House)» saca `isPartOf` BookSeries con position 1 |
| 22 filtros en cascada tipo Pasajes | cerrada | #2847 fusionada y Deploy Pages en verde (02:43Z). `node qa/catalogo-cascada-produccion.mjs https://davidportodiaz.com/recomendaciones/` el 24/12: OK en escritorio, Pixel 7 e iPhone 13 (rc=0, 0 fallos) |
| 22 Copilot prueba la web entera | cerrada | recorrido del 24/12 con su arreglo (`.ci/qa-web-entera-playwright-2026-12-24.md`); lo que queda para David pasa a la lista de abajo |
| 21 byline con papeles | fusionada → «aplicar campos de ficha» | mismo pendiente: 0 traductores/otros_papeles en datos |
| 21 relacionados de Amazon | fusionada → «aplicar campos de ficha» | mismo pendiente: 0 tambien_compraron/vieron en datos |
| 21 barrer «Más vendidos» por departamento | fusionada → «distintivo Más vendido» | #2792 fusionada; mas_vendidos_amazon = 0 en el catálogo |
| 21 cruzar departamentos con categorías | fusionada → «reclasificar con taxonomía Amazon» | lo sustituye `data/reading-amazon-rutas.json` (24/12: 23.855 libros) |
| 22 Copilot QA de los filtros | fusionada → «reclasificar» | es la QA tras el despliegue de esa fila |
| 21 fase 4 ADR 0011 páginas de autor | fusionada → «escáner aprovechar todo» | #2630 fusionada; la bio y la foto siguen en el escáner |
| 21 aplicar campos de ficha | abierta | data/ de main: 19 saga_amazon y 519 categorias_amazon; traductores, otros_papeles, tambien_*, mas_vendidos_amazon y peso_g en 0. La última ficha del registro es del 22/12 |
| 21 barrido completo 24 h | abierta | fondo.jsonl.gz del 23/12 23:07; falta aplicarlo al catálogo |
| 21 histograma / segunda mano / disponibilidad | abierta | #2822 en main; falta el dato publicado, y lo visible es para David |
| 21 impresos con ASIN B0 | abierta | #2764 fusionada; los bucle*.log no tienen líneas «Impreso B0» |
| 21 valoraciones en las tarjetas | abierta | producción: 15 de 48 tarjetas con estrellas (umbral de ≤ 30 días, #2753); el registro tiene valoración en 1.092 de 5.183, casi todas de noviembre |
| 21 portada del formato al filtrar | abierta | código en main; 0 `data-cover-kindle/audiolibro` en producción y 0 portadas_formato en datos |
| 21 distintivo Más vendido / Edición especial | abierta | «Edición especial» ya sale en producción (`catalogue-badge--edition`); «Más vendido»: 0, sin dato |
| 22 escáner aprovechar todo | abierta | falta una publicación de la auditoría; lo pintado es para David |
| 22 motor de listados se cierra al acabar | abierta | `bucle-20261223-200451.log` se corta a las 04:04 del 24/12 en vuelta 2 con 79.731 en cola, sin línea de cierre |
| 22 reclasificar con taxonomía Amazon | abierta | rutas en main; falta la QA tras el despliegue (también la de los filtros) |
| 22 rehacer procesos de fichas | abierta | falta que el jefe reactive textos-meta y gemini-meta |
| 24 manga como desarrollo personal | abierta (arreglo en la PR #2857) | producción: la ficha aún dice «Desarrollo personal». Cerrar cuando esté desplegado |

## Fallo arreglado (PR aparte, #2857)

`scripts/reading_taxonomy.py`: «hábitos» del título bastaba para clasificar un libro como desarrollo personal, y por eso «Los extraños hábitos de Tsumiki Ogami 05» (Ivrea) salía así. Ahora es una palabra débil (`TITLE_WEAK_WORDS`): vale si aparece en la materia, no sola en el título. `rule_supported` tampoco conserva ya, en un alta sin materia, una etiqueta que solo puso esa palabra. Medido con el catálogo de main: cambia 1 libro (el manga → `comic-y-novela-grafica`). Verificaciones: 2 tests nuevos; los 18 ficheros de test que usan `reading_taxonomy` pasan (155 ok, 1 skip); `puerta_previa.py` en verde. `test_reading_full_synopsis_taxonomy::test_month_only_publication_date…` también falla sin el cambio: ya fallaba antes y no tiene que ver.

## Lista de David

- Categoría junto a «Más vendido» en la tarjeta (cómo pintarla).
- Histograma de estrellas, segunda mano y disponibilidad por formato: si se ven y cómo.
- Escáner: libro más popular y lista completa en la ficha de autor, banderas de idioma, número de más vendidos al filtrar y «también compraron» como bloque propio.
- Del QA de la web entera: hub de sagas, paginación estática 543/504 y popup de canales encima del paginador.
- Valoraciones: con el umbral de ≤ 30 días no salen en todas las tarjetas (hoy 15 de 48). O se lee la valoración de todos los libros cada mes, o David cambia el umbral.

## Estado

- Main estaba en rojo («Contratos en main tras fusionar» failure) al abrir las PR; lo lleva la #2853. Las PR quedan con auto-merge.
- El QA de cascada se ejecutó desde PowerShell (en Git Bash salía con 255 tras el primer dispositivo). No queda ningún navegador abierto.
