# QA en vivo de fichas de libro (samuel55, 15/12/2026)

Script: `.ci/samuel55-fichas-vivo.py` (stdlib, pausas, respeta 429/Retry-After; no toca Amazon). Resultado crudo: `.ci/samuel55-fichas-vivo.json`.
Repetir: `python .ci/samuel55-fichas-vivo.py --n 300 --seed 55`.

## Muestra
300 fichas de 26.124 URLs del sitemap (`sitemap-libros-*.xml`), estratificadas con los datos locales: 100 futuras (fecha > 15/12/2026), 100 de 2026 ya publicadas, 100 anteriores; dentro de cada tramo, reparto por sello (rotando sellos al azar). Tag de afiliado esperado: `davidporto-21` (`AUTHOR_TAG` en `scripts/build-reading-catalogue.py`).

## Comprobado (cifras)
Ficha 200: 300/300. Enlaces Amazon revisados: 1.881 (tag y formato ASIN/ISBN-10), 0 fallos. Portadas distintas pedidas: 256 (200, image/*, no vacías), 0 fallos. Rutas internas distintas pedidas sin seguir redirecciones: 1.190 (autor, sello, género, relacionados, sagas), 0 no-200 y 0 con redirección. Relacionados revisados: 1.800, 0 apuntan a la propia ficha y 0 a otra edición de la misma obra (título completo + autor). Sinopsis vacías: 0; repetidas entre fichas (con título/autor neutralizados): 0. Precios <= 0: 0.

| Clase | Casos | Veredicto |
|---|---|---|
| Portada provisional tipográfica (`pcover`, "Portada provisional") | 44 fichas (14,7 %) | Marcadas; es el diseño previsto cuando no hay imagen, no es fallo |
| Fecha >= 2028 | 1 (`drenaje-biliar-percutaneo-principios-basicos-9788416534128`, 2105-07-17) | Ya cubierto por la PR #2303 (abierta, auto-merge); no se duplica |
| Sinopsis acabada a mitad de palabra | 1 real (`antequera-patrimonio-mundial...-9791388381577`: el dato `sinopsis_completa` viene cortado en "ibér" desde la fuente todostuslibros) | Caso suelto de datos, solo anotado |
| Sinopsis "sin punto final" | 3 (Minecraft, Universal Dance, Bridgerton 7) | Falsos positivos de mi heurística: terminan en lista de ISBN/colección o atribución, no están cortadas |

Ninguna clase supera 2 casos reales de fallo, así que **no hay cambio de código**; esta PR solo lleva informe y script.

## Notas del script
- Primera pasada con falsos positivos propios (arreglados antes de la cifra final): `amzn.to` del pie es un enlace del sitio, no de ficha; relacionados "misma obra" por título cortado marcaba volúmenes distintos de una saga; el parser de sinopsis se salía del `div` por etiquetas vacías.
- No comprobado: contenido real de las páginas de Amazon, ni ficha por ficha fuera de la muestra (300 de 26.124), ni la coherencia precio-vs-Amazon.

## Pendiente
- Aterrizar #2303 (fechas 2105/2107).
- Opcional (datos): recortar `sinopsis_completa` de Antequera a la última frase completa; valorar una regla genérica en el generador si aparecen más casos en otra muestra.
- CI no esperada, como se pidió.
