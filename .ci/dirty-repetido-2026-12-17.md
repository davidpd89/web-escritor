# PR DIRTY repetido (17/12/2026)

## Hecho
- #2401 (rama docs/pendientes-estado-real-1216): merge de origin/main en worktree aparte (sin force-push). Único conflicto: .ci/PENDIENTES.md, 3 bloques. En los tres manda main (más reciente): sellos >60 caracteres [x]; b6 [ ] con la medición del 17/12 (102 libros sin enlace) en vez de «hecho en #2376/#2378»; bloque de formatos idéntico salvo espacios. Se conserva el resto de la PR (informes y ticks).
- Causa de la clase: PENDIENTES.md es un fichero único de ~145 líneas que casi cada PR edita (17 commits de main en 3 días, 113 commits en total). Cualquier marca [ ]→[x] o línea añadida cerca de otra choca; al fusionarse una PR vecina la #2401 vuelve a DIRTY.
- Arreglo pequeño: `.ci/PENDIENTES.md merge=union` en .gitattributes (conserva ambos lados). Probado en un repo de prueba: dos líneas añadidas en el mismo punto se fusionan sin marcadores. Coste: un tick contradictorio de la misma línea sale duplicado y se borra a mano.
- Fila en .ci/PENDIENTES.md, sección ACTIONS (creada, no existía).

## No comprobado
- GitHub calcula «DIRTY» sin ejecutar drivers de .gitattributes: el union ayuda a `git merge` local/worktrees (resoluciones de los trabajadores), pero puede no quitar el DIRTY en GitHub. Verificarlo con la siguiente PR concurrente; la fila queda [ ] hasta entonces.

## Propuesta de fondo (no implementada, es grande)
Una entrada por fichero (.ci/pendientes/<slug>.md, frontmatter estado) y PENDIENTES.md generado por script (y ignorado/sin versionar en PR): dos PR nunca editan el mismo fichero. Requiere migrar ~145 líneas, ajustar scripts/agente/inicio.py y un contrato (test) que verifique que el generado coincide.

## Verificaciones
Puerta local: test_reparar_en_origen + test_check_reading_data_cobertura + test_gh_listas = 45 ok. Lo tocado son solo .gitattributes y .ci/*.md, sin código. Push hecho; CI de la PR sin comprobar (no es prueba aprobada).
