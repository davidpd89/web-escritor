# Reflow: K según el catálogo (2026-11-30)
- Fallo: run 46445872189 (#1636), shard 7/8 cortado por el tope de 70 min; sin fallo de maquetación visto en lo recorrido.
- Causa: K=7 fijo; las fichas pasan de 17.334 a 19.147 y los shards de 48-57 min (29/11) a 60-69 (30/11).
- Cambio: el job rotation cuenta las fichas y dobla K hasta <= 1.500 por franja (hoy K=14, 1.367).
- Comprobado: tests de la rotación en local; recuento real por la API sobre la rama de #1636.
- Pendiente: duración de los shards con K=14 en Actions. La cobertura completa de main pasa de 7 a 14 ejecuciones.
