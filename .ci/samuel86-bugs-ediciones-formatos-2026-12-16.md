# Ronda 86: ediciones, formatos y misma obra (2026-12-16)

Recorrido como lector de 60 fichas del sitio publicado con `qa/ediciones-formatos-lector.mjs publicada <informe>`
(Playwright, 1280x900, escala 1): 36 grupos de ediciones, todas las parejas «libro / cómic», 5 sin precio y 8 sueltas.
Cruzado con `data/reading-catalogue`: ISBN, bookFormat, páginas, fecha, editorial y precio del JSON-LD, páginas
visibles, y que cada enlace de «Otras ediciones» sea la misma obra.

| Fallo | Cómo reproducirlo | Causa | Arreglo | Test |
|---|---|---|---|---|
| «Otras ediciones» / «también se publica en» enlazaba adaptaciones como si fueran otra edición: «Odisea» (448 págs.) ↔ «Odisea (cómic)» (64), Don Quijote, La isla del tesoro, Los tres mosqueteros, La guerra de los mundos, Fahrenheit 451 (novela gráfica). En listas de autor/editorial/género el cómic se fundía en la ficha de la novela (y bajaba el recuento de obras). | Abrir `/recomendaciones/libros/odisea-comic-austral-comic-9788408270867/`; o el script contra `publicada` (11 hallazgos). | `group_editions` y el bloque de la ficha comparaban solo `edition_key`, que quita los paréntesis: «(cómic)» desaparecía. `reading-works.py` ya marcaba la adaptación como `probable`, pero la web visible no. | `work_group_key` = clave de edición + paréntesis de adaptación completo (`(cómic)`, `(novela gráfica)`, `(manga)`, `(adaptado…)`…), usado en `group_editions` y en la ficha; `edition_subject` ya no cuenta ese paréntesis. «(Mi primer cómic)» (colección) sigue agrupando. | `tests/test_reading_author_page.py::test_an_adaptation_is_not_listed_as_another_edition_of_the_original` (falla con el builder anterior: `[('1',['2'])]`) |

## Comprobado
- 60 fichas publicadas: sin errores de consola ni 4xx/5xx; ISBN, bookFormat, páginas, fecha, editorial y precio del JSON-LD coinciden con el catálogo; las páginas se muestran.
- Con el builder corregido, 0 grupos del catálogo real mezclan adaptación y texto original (script en memoria sobre 26.125 publicados).
- pytest: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_reading_author_page, test_reading_works: 67 passed.

## Pendiente / sin arreglar
- La web publicada seguirá mostrando el fallo hasta que se fusione y despliegue; después, repetir `node qa/ediciones-formatos-lector.mjs publicada ...` (debe dar 0).
- No se comprobó «falta una edición» de forma automática (el bloque de ficha muestra como mucho 4 y solo si hay ≥2 hechos); sin fallos vistos en la muestra.
- Posibles homónimos genéricos agrupados (p. ej. «Animales» 48 págs. / «Animales (Bebé feliz)» 10; «La granja» de Susaeta; «Pinocho (Cuentos de bolsillo)», 32 págs.) no se distinguen por título; no hay señal fiable sin revisar datos a mano. Anotado, no tocado.
- Sin solapes con PR abiertas (#2325–#2341 no tocan `group_editions`).
