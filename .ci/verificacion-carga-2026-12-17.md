# Verificación de la carga 16→17/12 (17/12/2026)

Run de la carga 49940446436 (workflow_dispatch 00:20Z, conclusión failure al final por la publicación; la mira la tarea a0). PR de datos: #2407 (OPEN, BLOCKED).

## 1. 422 de despacho y fotos de autor
- 0 «HTTP 422 / No ref found» en los logs de 49940446436 y 49954103437.
- Fotos de autor: solo el aviso «5 sin fichero ni alta en el almacén; sus fichas salen sin foto» (miguel-hernandez, ludwig-wittgenstein, william-blake, khalil-gibran, ai-yazawa), el comportamiento de #2286. En #2407, content-indexes (paginas), (catalogo) y (general) en success: 0 referencias huérfanas.
- Rojo de #2407: «Contratos Python (1/3)» por tests/test_salida_qa_js.py (3 scripts qa/), el main rojo que arregla #2409 (ya en main). No es de datos. No se ha tocado la PR de datos.
- El log trae muchos `fatal: path ... exists on disk, but not in 'HEAD'` (páginas nuevas); no hacen fallar el run.
- Esta carga reanudó los datos de #2345 «sin nueva consulta: 0 libros nuevos» (resumen_carga: pendientes de consulta 1).

## 2. Los 681 y su segunda tapa
`python scripts/formatos_perdidos.py` (con `PYTHONUTF8=1`; sin él falla con UnicodeEncodeError por «≈» en cp1252): 26.125 publicados, Kindle 6.729, audiolibro 857, pendientes {metodo 23.870, hito 756, espera 642, nuevo 704}.
Recuento propio sobre main (e2d8715) y sobre los datos de #2407, idéntico en ambos:
- con Kindle y audiolibro: 849; con un solo papel: **681** (igual que antes); con las dos tapas y los dos digitales: 153; con las dos tapas en total: 307.
- **Ganan segunda tapa: 0 de 681.** Ninguno de los 681 se ha buscado desde DISCOVERY_METHOD_DAY (15/12); la fecha formatos_amazon_buscados más reciente del catálogo es 2026-12-13. No hay relleno todavía: la carga reanudó sin consulta.

## 3. Relink de sellos (b6)
#2376 (MERGED 16/12 20:55Z) y #2378 (MERGED 16/12 14:22Z) están en main.
- Libros publicados sin enlace a sello cuyo sello sí resuelve (misma lógica que `publisher_for`): **102 en main** (Amarante 49, Ápeiron 42, Letra R 8, Vanadis 3) y 104 en #2407 (+1 Fragua, +1 Universidad del País Vasco). Esperado: 0. El contador `sellos_reenlazados` no aparece en el log.
- Diagnóstico: `relink_published` es correcto; se llama solo desde `catalogo_amazon.aplicar` y la carga 16→17 reanudó datos sin consulta, así que `aplicar` no corrió. No hay defecto que corregir en la función. No se ha tocado el código.
- Riesgo para el jefe: mientras #2407 siga abierta, cada reanudación vuelve a saltarse el relleno de formatos y el relink. Si se quiere, `relink_published` (offline, idempotente) puede correr también en la ruta de reanudación de scripts/refresh-reading-catalogue.py (~l.510); no lo he hecho porque toca la carga nocturna sin que haya un fallo probado.

## Hecho / pendiente
- Hecho: marcas en .ci/PENDIENTES.md (verificado 422, fotos; medidas 681 y relink, sin cerrarlas).
- Pendiente: volver a medir 681 y 102 tras la primera carga que consulte Amazon; ver arriba el riesgo de la reanudación.
- Temporales: borrados los ficheros de TEMP y /tmp/vc que he creado; no he abierto navegadores ni procesos.

Prompt para seguir: «Tras la primera carga que consulte Amazon, mide con scripts/formatos_perdidos.py y el recuento del informe .ci/verificacion-carga-2026-12-17.md cuántos de los 681 ganan segunda tapa y si quedan libros sin enlace a sello con ficha (esperado 0); si no, decide si relink_published debe correr también al reanudar datos.»
