# SEO: reciprocidad ampliada del carrusel (13/12/2026)

Sin workflows, sin noindex, sin secretos, sin ChatGPT.

## Hecho
- #2180 (sitemaps en lotes de ≤2.000) fusionada. #2183 (piloto ISBN 1.500 -> 4.500 con filtro de bloques casi idénticos, 962 -> 0 parejas ≥0,5 entre bloques) fusionada.
- Esta PR: `related_reciprocal` reescrito. Antes solo devolvía el enlace a quien ya te recomendaba (2 huecos); los 13.383 libros sin enlace en carrusel recomiendan casi solo libros populares con carruseles llenos. Ahora un libro flojo (≤2 entrantes) puede entrar en el carrusel de cualquiera de sus ~24 afines (mismo orden de afinidad), hasta 5 huecos por anfitrión, flojos primero, 5 rondas, cediendo solo un relacionado con ≥3 entrantes (y 2 más que el reforzado).
- Test de reciprocidad estricta sustituido por «el anfitrión está entre los afines del reforzado y cede ≤ RELATED_RECIPROCAL».

## Medición (build completo, 25.127 libros, `scripts/medir-enlaces-fichas.py`)
| libros | antes (main, informe 13/12) | después |
|---|---|---|
| con 1 entrante | 5.712 | 4.365 |
| huérfanos / inalcanzables / noindex | 0 / 0 / 0 | 0 / 0 / 0 |
| entrantes min/mediana/máx | 1 / – / 1.593 | 1 / 4 / 1.552 |
En carrusel solo (simulación): 0 entrantes 13.383 -> ~7.400; 0+1: 16.088 -> ~9.500.
Reducción real de «1 entrante»: -1.347 (-24%), no total: el límite es estructural (el reparto está dominado por libros populares).

## Comprobado
- `tests/test_reading_related_books.py`: 7 pasan en local. Build completo OK (29.515 archivos).
## No comprobado
- CI de la PR (se anota en la PR); calidad editorial de los nuevos relacionados (todos de los 24 afines, no revisados a mano); el «antes» no se re-midió con el mismo código de hoy (cifra del informe previo).

## Pendiente
- Piloto ISBN: siguientes tandas (4.500 -> 9.000 ...) una PR cada una, midiendo igual.
- Bajar más los 4.365: añadir enlaces fuera del carrusel (p. ej. desde la página del autor/serie) o ampliar RELATED_LIMIT.

## Prompt para continuar
«Lee `.ci/seo-reciprocidad-amplia-2026-12-13.md`. Si su PR está fusionada, sube `PILOT_LIMIT` a 9.000 en build-reading-catalogue.py midiendo duplicados con la técnica de `.ci/seo-piloto-isbn-4500-2026-12-13.md`; una PR.»
