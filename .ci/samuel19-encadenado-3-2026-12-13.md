# Encargo encadenado samuel19 (3.ª parte, 13/12/2026)

## Comprobado
- **Tarea 1 (Sonar S8705)**: ya resuelta y fusionada en main (#2197 y #2200 MERGED). `scripts/textos_web_bucle.py`: `--parte` validada por regex K/N (`parte_valida`, `argparse.ArgumentTypeError`), valores pegados a su opción (`--opcion=valor`), `int()/float()`, y marca `# NOSONAR` documentada en el propio código (argv como lista, sin shell, script propio). No hizo falta más cambio.
- **Tarea 2**: #2174, #2217, #2231, #2229, #2230, #2232 (y #2197/#2200) en estado MERGED. **#2213** estaba BLOQUEADA sin checks: tras `update-branch` el rojo real era el gate «Marcadores de salto de CI» (dos commits con `[skip ci]`, que pararían Deploy Pages tras el squash). Causa raíz corregida: rama reescrita a un solo commit limpio (mismo único fichero, `.ci/fichas-horas-editoriales-2026-12-13.md`) y empujada con `--force-with-lease`; auto-merge sigue activo. Estado al cerrar: ver Pendiente.

## Pendiente
- **#2213**: CI relanzada tras el reescrito; auto-merge activo (comprobar que fusiona).
- **Tarea 3 (#2215, DIRTY, 59 conflictos)**: no se cierra todavía; la carga de esta noche (cron 00:17 UTC) aún no ha corrido. Al abrir la PR de datos nueva: verificar que trae libros y cerrar #2215 con motivo «sustituida por #N».
- **Tarea 4**: depende de la misma carga. Con su artefacto `reading-intake-review` (ya trae `nodos_sin_mapear` y ejemplos): verificar orden (novedades → autores de novedades → autores con ficha → nuevos), mapear materias sin mapear con tests, fotos de autores y resúmenes. Los runs programados de hoy (07:54 dispatch en adelante) son anteriores a #2222 o solo «clock» (intake omitido): no sirven.
- Worktrees `.worktrees/s19-*` y `samuel19b`: borrar al terminar.

## Prompt para seguir
«Lee norma-corta.md y .ci/samuel19-encadenado-3-2026-12-13.md. Comprueba que #2213 fusionó. Si la carga nocturna ya abrió la PR de datos nueva: verifica que publica libros, cierra #2215 con motivo y haz la tarea 4 con el artefacto reading-intake-review.»
