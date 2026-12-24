# t16: tres semanales que nunca terminaban (24/12/2026)

Antes de empezar se revisaron `gh pr list` y `.ci/NOCHE-2026-12-24.md`: ninguno de los tres estaba arreglado hoy.
Los rojos se diagnosticaron con los registros de los runs; no se ha abierto ningún navegador.

## 1. broken-links.yml: cancelado a los 120 min en 5 de las 6 últimas semanas — PR #2967
- **Causa** (run 50757658398): lychee pasaba 117 min sin terminar. La auditoría completa pedía las ~64.700 portadas
  del almacén externo (mismo host `davidpd89.github.io`) de una en una (`--host-concurrency 1`, 750 ms): más de 13 h.
  El último programado en verde (23/11, 15 min) es anterior a que se activara el almacén (#1603, 27/11).
- **Arreglo**: lychee excluye el almacén en todos los alcances. El nuevo `scripts/check_store_covers.py` compara cada
  portada del manifiesto con la lista del repo de su almacén (clon sin blobs, sin gastar cupo de la API) y descarga
  de Pages una muestra diaria de 24 por almacén comparando el sha256. Si falla, el job falla.
- **Comprobado**: pruebas `tests/test_check_store_covers.py` (nueva) y `tests/test-link-input-selection.py`, más los
  contratos rápidos de la norma. Ejecución real contra los dos almacenes: 64.685 portadas, 0 ausentes, 48/48 en la
  muestra, 6 s.
- **Pendiente**: pasada completa lanzada a mano en la rama con `full_scan=true`: run 51672752416 (no se ha
  esperado). Queda por confirmar que el resto de lychee, ya sin portadas, cabe en 120 min.

## 2. atlas-directory-sync.yml: falla a los 140 min — PR de la rama fix/t16-atlas-presupuesto
- **Causa** (run 50724385549): `atlas_wikidata_feed.py` tardó 107 de los 140 min (de 03:55 a 05:42), con 43 de sus
  125 consultas fallidas. Lo que quedaba de job no daba para la CI de la PR (`PrAbierta: CI timed out`). Reproducido
  desde aquí: cada consulta, aunque sea de un solo país, agota los 60 s de WDQS y devuelve HTTP 500, porque el
  optimizador elige un mal orden de uniones.
- **Arreglo**: se fija el orden de las uniones (`hint:Query hint:optimizer "None"`: tipo → enlaces → país →
  coordenadas → web) y las etiquetas van fuera de la subconsulta; medido así, 0,3–13 s por consulta. Se hace un lote
  por idioma de etiqueta (`countries_per_query: "idioma"`), de modo que los nombres salen en el mismo idioma que antes:
  55 consultas en vez de 125. `max_runtime_seconds` baja de 7200 a 2400, para que el feed no pueda comerse el job.
- **Comprobado**: `tests/test-atlas-wikidata-feed.py` (prueba nueva de los lotes y de la forma de la consulta) y
  `tests/test_atlas_directory_allowed.py`. Ejecución real del feed sin `--apply` (pausa de 15 s): 17 min 40 s en total,
  frente a 107 min. Recogida real con pausa de 3 s: 55 consultas, 0 errores, 73 lugares (antes 28 con 43 errores),
  53 de los 58 del directorio confirmados.
- **Pendiente**: el job solo corre en main (`if: github.ref == 'refs/heads/main'`), así que la pasada manual se
  lanza tras fusionar: `gh workflow run atlas-directory-sync.yml --ref main` (o `-f dry_run=true`). Además, si la CI de la PR del bot sigue tardando más de lo que queda de job (el 22/12 tardó 2,7 h), el
  publicador vuelve a dar `PrAbierta` y deja la PR abierta para una persona. Es otra causa (espera síncrona de la CI)
  y no se toca aquí.

## 3. metodo-semanal.yml: cancelado a los 20 min — PR #2969
- **Causa** (runs 49419031964 y 50811709462): `consumo_actions.py --dias 7 --jobs` hace una llamada a la API por cada
  run de la semana (miles), y el GITHUB_TOKEN tiene 1.000 por hora.
- **Arreglo**: sin `--jobs`. Las métricas del método salen del listado de runs. Prueba
  `tests/test_metodo_semanal_cupo.py`: falla si vuelve `--jobs` con más de un día; comprobado que detecta la regresión.
- **Pendiente**: pasada manual en la rama: run 51672895894 (no se ha esperado).

## Notas
- La puerta local `puerta_previa.py` no acabó en 10 min y se paró, como dice la norma: la cubre Actions.
- Filas en `.ci/pendientes/actions/2026-12-24-{broken-links,metodo-semanal,atlas}-*`.
