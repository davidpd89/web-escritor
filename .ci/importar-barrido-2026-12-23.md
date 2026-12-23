# Importación del barrido de Amazon dentro del bucle (23/12/2026)

Pendiente de origen: «Bucle Amazon por barrido», línea de #2693: «Falta... automatizar el importar (tarea diaria antes de la carga)».

## Diagnóstico (código y log reales)
- Desde #2694, `Barredor.publicar` llamaba a `importar_barrido` solo cuando `estado['carriles'] != hoy`, es decir, en el
  primer `publicar` del día (00:00 Madrid). El estado local del 23/12 lo confirma: `carriles` 2026-12-23 y fondo.jsonl
  e importado.json con fecha de las 00:00.
- Con `--barrido 1` (`rapido=True`), `listing_turn` deja de llamar a `publicar` en cuanto se acaban las novedades del
  día: lo que el barrido lee durante el día no llegaba a la rama hasta la medianoche siguiente. La carga de las
  22:17 UTC veía datos de unas 23 h antes.
- El barrido escribe unos 50 MB/h en tarjetas.jsonl (95 MB de 09:58 a 12:06), y a las 09:58 rotó un fichero de 1 GB.
  La marca de bytes se hereda bien (`heredar_marca`).

## Decisión
Se hace dentro del bucle, sin una tarea nueva: `amazon_listados.Barredor.fondo_al_listado`, al que llama `publicar`.
- La primera vez del día hace lo mismo que antes: importa el barrido y aplica los dos carriles (la ventana y el cupo de 1.000 del pasado).
- Después importa cada `IMPORTAR_CADA` (3 h) y otra vez en cuanto pasa `ANTES_CARGA_UTC` (21:30 UTC), antes de la carga
  de las 22:17 UTC (`toca_importar`). En estas pasadas solo se aplica la ventana (`carriles_fondo(pasado=False)`): el
  cupo del pasado no crece dentro del día y el cursor no se mueve. Si entran libros nuevos, se publica en el acto en catalogo-estado.
- `reading-amazon-audit.listing_turn` llama a `publicar()` (sin forzar) también cuando las novedades ya están leídas.
  Así lo que queda pendiente se sube cada hora en vez de esperar al final de las 23,5 h.
- Pulso: patrón `importar_barrido` (solo cuenta las importaciones que leyeron tarjetas) y una comprobación nueva en
  config/pulso.json sobre el bucle.log de wt-amazon-edge-lector, con `max_horas` 7.

## Verificaciones
- Tests nuevos en tests/test_amazon_barrido_importar_bucle.py, con datos sintéticos. Cubren `toca_importar`: cada 3 h, la
  importación previa a la carga y marcas sin zona o rotas. Cubren un día entero, en el que la ventana entra cada 3 h,
  el pasado entra una sola vez y el cursor no se mueve. También cubren que `publicar` sube a la rama, que no se importa
  sin catálogo, que `listing_turn` llama a `publicar` y que un fallo de la rama no tumba el bucle, y el patrón y la
  configuración del pulso.
- Pasan en local: test_amazon_barrido*, test_amazon_listados*, test_reading_amazon_audit, test_pulso (144) y la puerta rápida de 4 ficheros (54).
- Se ajustó test_amazon_listados.BucleIntercalado: ahora `publicar(False)` también se llama en los turnos sin novedades.

## Carga nocturna (punto 4)
- Última carga con datos: run 51207164844 (23/12, de 00:20 a 04:39 UTC), artefacto reading-intake-review,
  carga-2026-12-23-todo.json. `semillas_amazon_listados` = vistos 7357, en_catalogo 670, **nuevas 5452**, con_fecha
  5672, fuera_de_ventana 181, **pasado 1997**, otra_edicion 0. Cumple: `pasado` informa (≈ 2 cupos de 1.000) y
  nuevas > 0.
- La respaldo 51228323243 da nuevas 204 y pasado 1997.
- La carga de esta noche (23/12, 22:17 UTC) aún no ha corrido.

## Pendiente
- La tarea web-escritor-amazon coge origin/main al relanzarse (cada 30 min si no corre, o en el próximo arranque).
  Tras fusionar hay que ver en C:/GIT/wt-amazon-edge-lector/.local/amazon-edge/bucle.log la línea «Carriles del fondo
  (solo ventana)» cada 3 h y una más después de las 21:30 UTC.
- En la carga del 24/12 hay que comprobar que `nuevas` incluye libros que el barrido vio el mismo día.
- La CI de la PR no se ha esperado (lo sigue el jefe).
