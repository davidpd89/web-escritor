# Jefe 15/12 tarde

## Comprobado
- PR #2299 (editoriales): 579 fichas confirmadas por todostuslibros, 6.709 libros enlazados (libros sin enlace: 13.882 → 7.173), 122 grupos reparados. LF verificado. En los libros solo cambian los campos de la editorial. Tiene auto-merge.
- #2296, #2297, #2298 y #2299 tienen auto-merge activo. En #2296 solo fallan los checks de SonarCloud, que no son obligatorios.
- 13:19: parado un samuel47 duplicado (PID 18508, lanzado a mano a las 12:51) que repetía la comparación de estilos de #2296. Sigue un único samuel: el 27244, con los filtros de la UI.
- Cadena de samuel: samuel47 → fechas (PID 10496) → fuente 2 de la carga (encadena-samuel-fuente2.ps1, PID 35344, tarea-samuel-fuente2.txt).

- 13:30: PR #2300 (auto-merge). Los 18 sellos con nombre «no válido» eran nombres reales con paréntesis, forma jurídica, letras catalanas o «/». Se arregla en origen y pasan 205 tests. Ápeiron, Amarante y Letra r se quedan en texto por diseño (`relevant_publisher`).
- #2297 fusionada. Wikidata emparejado en local sobre los datos de #2299: 65 fichas confirmadas (antes 31). La PR va cuando #2299 se fusione.
- Reflow en rojo en main a las 11:31: los shards fallan con «Unable to fetch environment espera-generados». Es un fallo de infraestructura, no del código. Hay un run nuevo (49539672401) en marcha.

- 14:10: había dos comparaciones de estilos de #2296 duplicadas, la mía y la de samuel; paré la mía. La de samuel terminó con 180 estados y 563.455 elementos comparados: 0 diferencias. #2296 no cambia nada visual.
- #2300: SonarCloud marcó la regex del paréntesis final (retroceso superlineal). Simplificada en d6c4684b935, con 111 tests verdes. #2298 fusionada.

- #2300 fusionada. Reflow de main (run 49539672401) en verde: el rojo anterior era de infraestructura.
- samuel47 abrió #2302 (filtros de la UI, con auto-merge). Su proceso seguía vivo por un `esperar_requeridos.py` en segundo plano que bloqueaba la cadena. Lo paré; la CI de #2302 la vigilo yo. La cadena «fechas» arrancó (claude 17036) y fuente 2 (35344) espera a que termine.

## Pendiente
- Cuando #2299 se fusione: PR de Wikidata y `editoriales_desde_libros.py --escribir` para los 18 sellos.
- Sellos rechazados al crear fichas: alias de los 3 sellos del directorio y revisión de los 18 nombres no válidos (C:/tmp/rechazados.json).
- Wikidata para las fichas nuevas y los sellos de 1-2 libros.
- Carga 15→16/12: lote 2 sin 422, lote 3 sin fotos de autor, #2285 cerrada o sustituida.
- 17/12: medir-ci. 18/12: descongelar la CI.
