---
estado: "[x]"
prioridad: "alta"
tarea: "PENDIENTES.md único: cada fusión deja DIRTY a las demás PR → una fila = un fichero en .ci/pendientes/"
pr: "#2401"
---
PENDIENTES.md único: 10 PR abiertas lo editan (#2425 #2423 #2422 #2416 #2401 #2383 #2381 #2375 #2370 #2368) y cada fusión deja DIRTY a las demás; merge=union no vale en GitHub (#2401 volvió a DIRTY minutos después de resolverla). Arreglo permanente: un fichero por entrada en .ci/pendientes/<seccion>/ + índice generado sin versionar (scripts/pendientes_indice.py) + contrato tests/test_pendientes_por_fichero.py. [x] cuando esté en main y dos PR concurrentes con filas nuevas se fusionen sin DIRTY (verificado en real).
  - Falta: scripts/pendientes_indice.py y tests/test_pendientes_por_fichero.py ya están en main (#2427); falta ver dos PR concurrentes con filas nuevas fusionarse sin DIRTY.
  - 23/12: verificado: .ci/PENDIENTES.md no se versiona; varias PR concurrentes con filas nuevas se fusionaron sin DIRTY (p. ej. #2443, #2446 y #2447 el 17/12 entre 22:29 y 22:55).
