---
estado: "[ ]"
prioridad: "alta"
tarea: "Contratos Python 2/3: test_atlas_integration_real_catalogue tardaba 347-456 s (ruta crítica del shard; p50 del job 13 min, 3.770 min/3 días)"
pr: ""
---
Contratos Python 2/3: test_atlas_integration_real_catalogue tardaba 347-456 s (jobs 158495148313, 158505165203; ruta crítica del shard, p50 del job 12,9 min).
  - Causa: llamaba a canonical_links (indexa los ~26.000 libros) una vez por libro publicado: O(n²).
  - Arreglo permanente: una sola llamada con una obra por libro; mismas validaciones y la misma comprobación de página por libro (local: 1,8 s el tramo de enlaces). PR actions-colas-2412.
  - Cerrar con x cuando «Contratos más lentos» del shard en main ya no lo muestre arriba.
  - 24/12: #2848 fusionada 02:13 UTC; el último main-contratos (51483739949, SHA 12c37fa sin #2848) aún mide 437 s. Cerrar con el primer run de main que incluya #2848.
