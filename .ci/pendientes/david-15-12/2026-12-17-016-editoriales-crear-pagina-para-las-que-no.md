---
estado: "[x]"
prioridad: "normal"
tarea: "Editoriales: crear página para las que no la tienen, enlazarlas desde fichas/tarjetas y a…"
pr: "#2299, #2305"
---
Editoriales: crear página para las que no la tienen, enlazarlas desde fichas/tarjetas y añadir su información (Wikidata/web). → #2299 fusionada (579 fichas); sameAs Wikidata ya en main; emparejado nuevo en PR #2305. samuel49 (15:50): fichas de sello finas → noindex. → fusionada 15/12
  - 15/12 EN CURSO (jefe, worktree jefe-edit): `scripts/editoriales_desde_libros.py` crea las fichas confirmadas por todostuslibros (sellos de 3 o más libros) y enlaza los libros; medido: 53 % de los libros sin enlace, 883 sellos candidatos; prueba con 25 sellos: 14 fichas y 1.164 libros. Después: PR solo de data+scripts y auto-merge. Luego: Wikidata (editoriales_wikidata.py) y los sellos con 1-2 libros. Anotado: los grupos de las fichas antiguas con ruido («CAPITÁN SWING LIBROS») → reparar con `group_for`.
  - 15/12 13:20 HECHO, PR #2299 con auto-merge: 579 fichas creadas, 6.709 libros enlazados (sin enlace: 13.882 → 7.173) y 122 grupos reparados. LF verificado; en los libros solo cambian los campos de la editorial. Regeneración de páginas: run 49537602363. FALTA: confirmar la fusión, añadir los alias de los 3 sellos del directorio (lista en C:/tmp/rechazados.json), revisar los 18 nombres no válidos, pasar Wikidata a las fichas nuevas y tratar los sellos de 1-2 libros.
  - 15/12 tarde: los 3 sellos del directorio (Amarante, Ápeiron, Letra r) NO llevan alias: `relevant_publisher` los deja fuera a propósito (modelo por verificar / mixto / coedición) → quedan en texto POR DISEÑO. Los 18 nombres «no válidos» eran reales: arreglado en origen (rama jefe/sellos-nombres: `bare_name` quita paréntesis y forma jurídica, letras Unicode y «/»; LEGAL_FORM único compartido con publisher_key; test). 205 tests verdes. FALTA: tras fusionar #2299, rebasar y `editoriales_desde_libros.py --escribir` para crear esas fichas.
