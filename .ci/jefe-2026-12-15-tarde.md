# Jefe 15/12 tarde

## Comprobado
- PR #2299 (editoriales): 579 fichas confirmadas por todostuslibros, 6.709 libros enlazados (libros sin enlace: 13.882 → 7.173), 122 grupos reparados. LF verificado. En los libros solo cambian los campos de la editorial. Tiene auto-merge.
- #2296, #2297, #2298 y #2299 tienen auto-merge activo. En #2296 solo fallan los checks de SonarCloud, que no son obligatorios.
- 13:19: parado un samuel47 duplicado (PID 18508, lanzado a mano a las 12:51) que repetía la comparación de estilos de #2296. Sigue un único samuel: el 27244, con los filtros de la UI.
- Cadena de samuel: samuel47 → fechas (PID 10496) → fuente 2 de la carga (encadena-samuel-fuente2.ps1, PID 35344, tarea-samuel-fuente2.txt).

## Pendiente
- #2296: diferencias de estilos calculados entre main y v104 (C:/tmp/css44/comparar.log).
- Sellos rechazados al crear fichas: alias de los 3 sellos del directorio y revisión de los 18 nombres no válidos (C:/tmp/rechazados.json).
- Wikidata para las fichas nuevas y los sellos de 1-2 libros.
- Carga 15→16/12: lote 2 sin 422, lote 3 sin fotos de autor, #2285 cerrada o sustituida.
- 17/12: medir-ci. 18/12: descongelar la CI.
