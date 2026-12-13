# Lotes agrupados por autor — 13/12/2026

Worktree propio `.worktrees/textos-agrupar-20261213`, rama `codex/textos-agrupar-20261213`, desde `origin/main`. Memoria no consultada ni editada. Sin cambios en workflows ni conexiones a puertos protegidos.

## Cambios comprobados

- `reading-texts.py run/prompt --agrupar-autor`: agrupación estable por conjunto de autores normalizados; sin autores, saga/colección explícita o id individual. Un grupo corto se completa con el siguiente. Conserva prioridad, dirección inversa, partición por id, apartados y reservas atómicas.
- Tamaño predeterminado 20 con agrupación, 5 sin ella; `--batch` explícito prevalece. Tamaños no positivos se rechazan. Desactivado por defecto en el código general.
- Solo con más de 5 libros, el prompt recuerda usar los módulos de cada id y nombrar literalmente un título de su propio catálogo afín. No cambia VERSION, hash, validador ni contrato de fichas vigentes.
- `textos_web_bucle.py` y `meta_bucle.py` propagan ambas opciones; Meta las conserva tras reiniciar su supervisor mediante `META_AGRUPAR_AUTOR`/`META_BATCH`. No se modifica ni reinicia el Meta 9265.
- `textos_web_carriles.py`: lanzador de la tarea 9229/9239, con código fijado en el worktree verificado, bloqueo del servicio anterior y rutas explícitas conservadas. No cambia checkout bajo hijos activos; deja el reparto Gemini inicio/Meta final y las reservas comunes.
- **57 pruebas dirigidas aprobadas:** 8 de agrupación/prompt, 6 de reservas, 4 de partición, 2 de reencolado, 4 regresiones de conversación/validación, 10 del lanzador web, 6 de opciones Meta, 14 del supervisor Meta y 3 del lanzador de ambos carriles. `git diff --check` aprobado. Revisión propia: sin cambios en publicación, liberación o renovación de reservas. No se repite el barrido completo de contratos del catálogo ni se ejecutan workflows durante la congelación.

## Medición real aislada y validación final

| Configuración | Tiempo real | Lotes cerrados | Archivos | Completas válidas | Parciales | Válidas/min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Agrupación, batch 20 | 3601,16 s | 40 | 302 | 267 | 35 | **4,45** |
| Control sin agrupar, batch 5 | 906,99 s | 10 | 41 | 38 | 3 | **2,51** |

**Mejora observada: 1,77× frente al control de 5 y 2,22× frente a la referencia de 2 válidas/min. Supera el umbral solicitado de 1,5×.**

Mismo catálogo y código del generador, estados y salidas separados, perfil propio copiado tras cerrar el origen, puerto 9229 y extensiones deshabilitadas. Un chat por lote y correcciones normales. Sin publicación. El denominador incluye arranque de Edge, preparación y recorrido de cola; cada driver se corta al acabar la ventana. Los códigos 124/1 corresponden a esos cortes deliberados, no a una suite aprobada ni a salida natural del driver. Cada archivo se validó una sola vez al final, comprobando errores, descartados y hash vigente; las parciales no cuentan como válidas. Cero archivos posteriores al corte contabilizados.

El control de 15 minutos se fijó antes de iniciarlo. Es secuencial, más corto y con mayor peso del arranque en frío; no demuestra paridad de cupos ni una mejora causal aislada de la frase extra del prompt. No se probaron batch 10/30 ni se extrapola rendimiento diario. La medida sostenida de una hora corresponde exclusivamente al agrupado de 20.

Rechazos restantes del estado agrupado: 76 sin respuesta, 30 con afines ausentes, 20 bajo el umbral de contenido, 19 sin título del catálogo afín, 10 con `esta_edicion` no permitido; cero `como_se_utiliza` no permitido. Las clases pueden coexistir en una ficha y no son tasas comparables con el control de menor duración. El recordatorio extra mantiene el validador estricto; no elimina todos los fallos de afines o módulos. No se atribuye una mejora del prompt a una prueba A/B que no se ha hecho.

Evidencia local: `.local/benchmark-agrupar/{resultado,validado,control-15-min}.json`, salidas `batch-{20,5}/out`, arnés `.local/benchmark_agrupar.py`, limitador de control y validador final. Sin secretos ni textos generados en git.

## Servicio, fallos y PR

Fallo inicial de preparación: `Stop-ScheduledTask` no cierra los hijos del supervisor. Se abortó sin adoptar el navegador ocupado y se restauró la tarea. Corrección local: identificar los árboles exactos de esa tarea antes de pararla y cerrar esos árboles, nunca procesos por nombre ni otros perfiles. El segundo intento completó las dos ventanas y restauró la tarea original en `finally`. Durante el ensayo se pausaron los dos carriles de esa tarea; 9265 se conservó.

**Activado y comprobado:** acción de `web-escritor-gemini-meta-9229-9239` hacia `scripts/textos_web_carriles.py --base <base anterior> --agrupar-autor --batch 20`, desde este worktree operativo bloqueado. Conserva perfiles, estados, salida, horario y ajustes existentes. Código activo `29bb9202688`, probado localmente mientras la PR espera fusión; no se sustituye por main sin la opción. La acción anterior y el manifiesto están en `.local/benchmark-agrupar/{accion-anterior,activacion}.json`.

Al comprobar argumentos se detectó la imposición heredada de 2 min por turno del lanzador web, distinta del ensayo. Se retiró y se añadió una regresión: usa el presupuesto predeterminado del driver, como el benchmark. Para editar se restauró temporalmente el servicio anterior; tras aprobar las 10 pruebas del lanzador, se fijó el ajuste y se reactivó la tarea agrupada. Comprobación final en `verificacion-servicio.json`: tarea Running, dos drivers con agrupación/batch 20 y sin imponer `--wait-min`, cero procesos temporales del ensayo, cero Edge de su perfil y perfil temporal eliminado. Los servicios 9229/9239 siguen activos por encargo; los ajenos se conservan. Se comprueba arranque y configuración, **no una nueva hora de producción ni el rendimiento de Meta**.

PR [#2200](https://github.com/davidpd89/web-escritor/pull/2200), con `[skip ci]` y solicitud de auto-merge. El único vigilante `esperar_requeridos.py --plazo 5 --fusionar` terminó sin aprobación: diez checks requeridos pendientes durante la congelación. No se relanzan workflows ni se repiten consultas de CI; **fusión pendiente, no aprobada**.

Pendiente: fusión/CI cuando se descongele y comprobar la producción habitual; batch 10/30 y rendimiento sostenido de Meta no medidos. Conservar este worktree operativo mientras la tarea lo utilice; la actualización automática del código queda fijada a esta versión verificada hasta integrar main.

Continuar: «Lee norma-corta.md y `.ci/textos-agrupar-autor-2026-12-13.md` en el worktree textos-agrupar-20261213. Conserva el servicio activo; sigue únicamente la fusión de #2200 y su actualización posterior a main, sin repetir benchmark ni validación ni tocar puertos protegidos».
