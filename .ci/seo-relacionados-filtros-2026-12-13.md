# Filtros de calidad en related_reciprocal (13/12/2026)

Sin workflows, sin noindex, sin ChatGPT, sin secretos. Continuación de `seo-calidad-relacionados-2185-2026-12-13.md`.

## Cambios (`scripts/build-reading-catalogue.py`)
- `_reinforce_ok`: un libro flojo solo entra en el carrusel de otro si hay mismo autor, o (público compatible: infantil nunca con otro público ni con «sin dato», dos públicos conocidos iguales; edades a menos de 5 años; y **≥2 categorías compartidas**).
- `series_key`: tomos de una serie («Fire Force 22», «Princess Jellyfish n.º 08/09: 8 (Manga Josei)») = misma obra: no se refuerzan entre sí ni dos tomos en un mismo carrusel.
- `scripts/medir-relacionados.py` (nuevo): mide entrantes del carrusel con el mismo código del build (sin generar HTML; ~2,5 min).
- 2 tests nuevos en `tests/test_reading_related_books.py`.

## Medición (25.127 libros publicados, entrantes por carrusel)
| | base | antes (#2185) | ahora |
|---|---|---|---|
| 0 entrantes | 13.383 | 7.443 | 8.070 |
| 1 entrante | 2.705 | 2.051 | 2.032 |
| enlaces nuevos | - | 19.512 | 17.732 |
| huérfanos creados | - | 0 | 0 |
| otro autor, cruce de público (estricto) | - | n/d | 0 (test) |
| otro autor, <2 categorías comunes | - | 4.525 (incl. mismo autor) | 0 |
| mismo tomo/serie | - | 2 en muestra | 0 |

Coste: 627 libros más con 0 entrantes que antes (siguen 5.300 menos que la base); los de 1 entrante bajan un poco. No hay huérfanos nuevos.

## Muestra de 30 (a intervalos regulares, juicio mío, un solo evaluador)
Afines claros ~20 (67 %, antes 53 %), dudosos ~7, flojos ~3 (Biblioteca Superman 19 -> Béllum, El barco de Teseo -> Las tres tentaciones, Contigo bajo la lluvia -> Hermanas de verano). Sin cruces infantil/adulto ni tomos de la misma serie.

## Verificado
- `python -m unittest discover -s tests -p test_reading_related_books.py`: 9 tests OK.
- Medición antes/después con el script (resultados arriba).

## Pendiente
- Parte 2 (enlaces fuera del carrusel, bloque «Más de este autor/colección», midiendo duplicados): no hecha, va en sesión nueva.
- La medición es del carrusel; el HTML completo no se ha generado (los enlaces de menús/autores no cuentan).
- `.worktrees/pilot15000` era una carpeta vacía, no un worktree: borrada.
