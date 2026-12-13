# Lotes agrupados por autor — 13/12/2026

Worktree propio `.worktrees/textos-agrupar-20261213`, rama `codex/textos-agrupar-20261213`, desde `origin/main`. Memoria no consultada ni editada. Sin cambios en workflows ni conexiones a puertos protegidos.

## Cambio y comprobaciones

- `reading-texts.py run/prompt --agrupar-autor`: agrupación estable por conjunto de autores normalizados; sin autores, saga/colección explícita o id individual. Un grupo corto se completa con el siguiente. Conserva el orden de prioridad de grupos y libros, incluidos recorrido inverso, partición por id, apartados y reservas atómicas.
- Tamaño predeterminado 20 con agrupación, 5 sin ella; `--batch` explícito prevalece. Tamaños no positivos se rechazan. Sin activación productiva por defecto.
- Solo con más de 5 libros, el prompt recuerda usar los módulos de cada id y nombrar literalmente un título de su propio catálogo afín. No cambia VERSION, hash, validador ni contrato de fichas vigentes.
- **24 pruebas dirigidas aprobadas:** 8 nuevas, 6 de reservas, 4 de partición, 2 de reencolado y 4 regresiones de conversación/validación. `git diff --check` aprobado. Revisión propia del diff: no se modifican publicación, liberación ni renovación de reservas. No se repite el barrido completo del catálogo ni se ejecutan workflows durante la congelación.

## Medición real, todavía en curso

Arnés local `.local/benchmark_agrupar.py`; evidencia sin textos ni secretos en `.local/benchmark-agrupar/resultado.json`. Dos ventanas previstas de una hora: agrupado 20 y control 5, mismo catálogo y código, estados y salidas separados, sin publicación. El denominador incluye arranque de Edge y preparación; se corta el driver al completar 3600 s para no contar lotes acabados fuera de ventana. Las fichas guardadas se validarán de nuevo una sola vez al terminar: guardadas no equivale a válidas completas.

Fallo de preparación: `Stop-ScheduledTask` no cierra los hijos del supervisor. El primer intento abortó antes de abrir un navegador propio porque 9229 seguía ocupado; restauró la tarea. Corrección local: identificar los árboles exactos de esa tarea antes de pararla y cerrar esos árboles, nunca procesos por nombre ni otros perfiles. El segundo intento inició la medición. La tarea original se restaura en `finally`, sin modificar acción, horario, código ni perfiles originales; su pausa temporal evita competir por 9229 y duplicar navegadores. No se interviene el Meta 9265.

Pendiente: terminar ambas ventanas, validar resultados, comparar válidas/min con 2/min y con control 5. Activación en tarea/lanzador condicionada a mejora >=1,5x. No hay evidencia todavía para activarla. El arnés propio y Edge temporal deben cerrarse antes del cierre de sesión; la tarea de usuario debe quedar restaurada.

Continuar: «Lee norma-corta.md y este informe. Comprueba el resultado del benchmark ya lanzado; no lo dupliques. Completa validación, comparación y activación solo si mejora >=1,5x; conserva los servicios del usuario».
