# Fallo de materializar en el runner social: sin datos nuevos (2026-12-16)

- Tarea: arreglar en origen el builder que falla («materializar falló ... en build-....py» de refresh.log).
- Comprobado: PR #2389 fusionada (2026-12-16T21:06Z). refresh.log: último «materializar falló» es de 16:38Z
  (anterior a la fusión) y con el formato antiguo: sin «en build-x.py», solo `build-reading-catalogue.py` aparece en la traza truncada.
  Tras la fusión hay un publish (22:14Z) pero ningún intento de materializar con el formato nuevo
  (--asegurar-dia: una vez por día de Madrid, y ya hubo uno hoy a las 16:38Z; además el runner puede no tener aún el código nuevo).
- Conclusión: condición de la tarea NO cumplida; no hay causa real del fallo y no se ha tocado código.
- Pendiente: tras el primer día de Madrid nuevo (17/12) con refresco posterior a #2389, leer la línea «materializar falló rc=1 en build-....py: <stderr>»
  y arreglar ese builder en worktree nuevo sobre origin/main.
