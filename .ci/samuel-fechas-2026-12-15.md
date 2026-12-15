# Fechas imposibles y títulos con autor/sello (15/12/2026)

## Cambios
- Regla nueva `fecha_imposible` en `scripts/reparar_en_origen.py` (detector `fecha_publicacion_imposible`, compartido con el contrato `tests/test_fecha_publicacion_smoke.py`, clasificado en `FAMILIAS_ESPECIFICAS`). Umbral: más de 365 días por delante de hoy (fecha exacta, mes o año).
- Reparación: ficha previa con fecha posible si existe; si no, se retira `fecha_publicacion`/parcial/año y la frase «Publicación editorial: …» de la descripción. Nunca se inventa fecha.
- Datos: 15 libros reparados (isbn-9788419982445, 9788466393164, 9788425373213, 9788466382052, 9788430979639, 9788499269986, 9788403524804, 9788494657221, 9788416534128, 9788499267876, 9788418949906, 9788425371318, 9791387724566, 9782387151414, 9788491292203).

## Medido
- Catálogo: 26.213 libros. Fechas > hoy+12 meses: 15 antes, 0 después. Hueco real en los datos: la última preventa legítima es 2027-11-16; la siguiente fecha es el relleno 2028-01-01 (19 fechas de 2027 intactas).
- todostuslibros por ISBN (15 consultas): devuelve la MISMA fecha imposible (o no tiene ficha: Jonglez, ICM) → no hay fuente alternativa, de ahí quitar la fecha.
- Efecto en la web: el código (`upcoming_books`, `.ics`, orden por fecha) trataba cualquier fecha > ancla como «próximo lanzamiento»: los 15 salían como futuros con años absurdos. Sin fecha dejan de salir ahí y siguen publicados. No se comprobó la web desplegada.
- Ningún contrato lo detectaba antes (el único con fechas de libro era el de precios/cronología).
- Cuarentena: 0 libros apartados (todos reparables).

## Títulos con autor o sello (punto 2): sin regla, a propósito
- «Autor. Título» donde el autor coincide con `autores`: 83 casos en 26.213. Revisada la lista entera: casi todos son falsos positivos legítimos (series/marcas «Disney.», «Star Wars.», «Academia Unicornio.», «Bob Esponja:»; monografías cuyo sujeto es el autor: Michael Douglas, Steve McQueen, Aubrey Beardsley; colecciones «Libros de Autor»). Quitar el prefijo rompería títulos buenos y ningún criterio automático los separa.
- «Eduardo García de Enterría. Obra jurídica completa» es el título real de la obra (el otro ISBN 9788410859715 lo repite en minúsculas); no es reparable en origen sin criterio editorial.
- Sello al inicio del título: 5 casos, todos autoediciones donde editorial = título (falsos positivos).
- «Y así yo cuido el planeta» (isbn-9786073870405): su título es «Y Así Yo Cuido El Planeta / This Is How I Care for Our Planet»; no lleva autor ni sello dentro (la editorial Aguilar no aparece). El hallazgo de GPT no se reproduce; lo suyo es mayúsculas de título inglés y bilingüe, otro asunto.
- `editorial_en_titulo` (paréntesis final) sigue cubriendo el caso real del sello.

## Verificado en local
- pytest: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_fecha_publicacion_smoke, test_market_published_offer_chronology → 39 passed.
- `check-reading-data.py` local no es concluyente: exige HTML generado que no va en git (lo corre la CI).

## Pendiente
- CI de la PR (auto-merge). No se regeneró `recomendaciones/` ni `pagefind/` (lo generado no va en git desde #1934).
- Si se quiere partir «Autor. Título», decisión editorial de David (83 casos, ver arriba).
