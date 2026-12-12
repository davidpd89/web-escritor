# SEO fichas: señales editoriales, piloto por ISBN y sitemap (12/12/2026)

Sin noindex, sin cambios en workflows. Sin secretos.

## 1. Señales editoriales (PR #2176, fusionada)
- `editorial_signals()` en `scripts/build-reading-catalogue.py`: bloque `<details class="catalogue-details catalogue-signals">` en ficha de libro y de autor. Dice cómo se ordenan los relacionados, de dónde salen los datos (editorial/fuente bibliográfica, ISBN, Amazon.es), la fecha real del último precio comprobado (si no hay fecha, no la afirma) y el aviso de afiliación con `rel="sponsored"`, con enlaces a `#como-se-verifica` y `#afiliacion` de la política.
- Los enlaces de compra ya llevaban `rel="sponsored nofollow noopener noreferrer"`; no se tocaron.
- Peso: unos +0,9 KB por ficha sin comprimir (coraline 40.456 B; autor Neil Gaiman 66.167 B con el bloque). Estilos existentes: sin CSS nuevo.
- Se retiró «sin pagos de editoriales» porque la política no lo afirma; solo se dice lo que sí dice.

## 2. Piloto de contenido por ISBN (esta PR)
- `isbn_facts_block()` («Esta edición en datos»), tras la sinopsis, solo en las 1.500 fichas sin textos propios y con la sinopsis más corta (`PILOT_LIMIT`). Usa solo datos presentes: formato, páginas, fecha, otras ediciones del mismo título, lugar en la saga y orden de lectura, dos libros parecidos del carrusel. Cada frase se omite si falta su dato; con menos de dos frases no hay bloque. No reformula sinopsis.
- Medición con `scripts/textos_casi_duplicados.py` (shingles 5, umbral 0,5) sobre la muestra de `tests/reading_muestra.py` (970 fichas piloto):
  - Antes (sinopsis de esas fichas): 91 parejas ≥ 0,5.
  - Bloque nuevo: 49 parejas ≥ 0,5. Primera versión sin título/autor: 1.082 (demasiado plantilla); añadir título y autor lo corrigió.
- No medido: el catálogo completo (el build tarda más de 10 min) ni el efecto en tráfico/indexación.

## 3. Sitemap frente a producción (solo lectura)
- `sitemap.xml` es un índice con 30 hijos (`sitemap-libros-<letra>`, autores, editoriales, páginas). 29.672 URLs, 0 duplicadas, todas en `https://davidportodiaz.com/`.
- Fichas de libro en producción: 25.127 = libros publicados en los datos (0 faltan, 0 sobran).
- `lastmod` varía por fichero (7–40 fechas distintas por hijo): no es una fecha única global. `sitemap-paginas.xml`: 379 URLs, 345 con `lastmod` (34 sin).
- Desviación respecto al plan (lotes de 1.000–2.000): 4 hijos lo superan (libros-l 4.408, libros-e 4.141, autores 3.690, libros-c 2.088). Muy por debajo del límite del protocolo (50.000); es una recomendación opcional, no un fallo.
- No comprobado: que el sitemap generado en CI (tras el build) coincida byte a byte con el publicado; solo se contrastó producción con los datos.

## Verificaciones
- PR #2176: CI obligatoria verde, fusionada.
- Esta PR: aserciones de `editorial_signals` ejecutadas a mano (OK); `test-reading-catalogue.py` y `test-reading-card-title-integrity.py` no se pueden ejecutar en local sin el catálogo generado (lo construye la CI); el resultado de la CI de esta PR se anota abajo si llega a tiempo.

## Pendientes
- Decidir si ampliar el piloto más allá de 1.500 fichas tras ver la CI y GSC.
- Opcional: dividir los 4 sitemaps grandes en lotes de ≤ 2.000.

## Prompt para continuar
«Lee `.ci/seo-senales-piloto-sitemap-2026-12-12.md`. Comprueba que la PR del piloto por ISBN está fusionada y su CI en verde; si no, arregla solo el rojo. Después, una tarea: P0 enlazado interno (0 huérfanas) o dividir sitemaps grandes.»
