# pendientes_indice.py --estado (18/12/2026)

Cambios
- `scripts/pendientes_indice.py`: `--estado <id-o-fichero> [x|~| ]` cambia el estado de una fila existente (x = `[x]`, ~ = `nota`, espacio = `[ ]`).
  `--pr N` añade la PR (sin duplicar) y `--nota "texto"` añade una línea al final; se combinan con `--estado` o van solas.
  La fila se identifica por id (nombre sin fecha ni .md, p. ej. `fusion-015`) o por ruta; id ambiguo en varias secciones = error.
  Solo toca el fichero de esa fila y regenera `.ci/PENDIENTES.md` (ignorado por git). `--nuevo --estado` sigue funcionando.
- `tests/test_pendientes_por_fichero.py`: 9 tests nuevos (estado por id/ruta, alias, pr+nota, solo un fichero tocado, errores).
- `C:/Users/pblac/ia/norma-corta.md`: línea de filas menciona `--estado` (copia `.bak-1218i1`).

Comprobado
- `pytest tests/test_pendientes_por_fichero.py`: 33 passed en local.

Pendiente
- `puerta_previa.py` superó 600 s en local y se cortó: la cubre Actions.
- CI de la PR y auto-merge: los vigila el jefe.

Prompt para seguir: «Revisa la PR pend-estado-1218 (--estado en pendientes_indice.py); si CI falla, corrige y empuja.»

- Sonar (18/12): causa = ruta de CLI abierta con read_text/write_text en cambiar_estado (Path Traversal, new_security_rating=3). Arreglo = buscar_fila solo devuelve ficheros del listado de la carpeta y `ruta_dentro()` exige que queden dentro de .ci/pendientes/; 2 tests con "../". Estado Sonar: pendiente de comprobar tras el push.
