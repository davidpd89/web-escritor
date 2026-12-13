# Fichas: ventana completa y origen de /editoriales/ — 13/12/2026

## Resultado

- Leídas la norma corta y `.ci/seo-fichas-jsonld-h1-2026-12-12.md` desde `origin/main`. H1 fusionado en #2165 (`8cbc70285bb`). Worktree propio: `.worktrees/fichas-horas-1213`, rama `codex/fichas-horas-1213`. No se modifica la memoria ni otros trabajos.
- **El arreglo solicitado ya estaba aplicado** en la copia operativa de `bucle_fichas.py` (última escritura 12/12 21:24:55): elimina el reparto 0,6 y repite autores mientras queden al menos 0,5 horas, con pausa de 120/900 s. Es un lanzador local no versionado; no se ha modificado ni reiniciado el servicio desde esta sesión.
- **Reanudación real comprobada** en `bucle_fichas.log`: fin 12/12 14:31, código 0; nuevo inicio 13/12 00:05 con **23,9 h**, seguido de textos «guardado» (Alice Kellen, Anabel Hernández, etc.). Log actualizado a las 11:53; tarea `web-escritor-textos` Running, lanzador PID 35652 con argumento 23.93. Se conserva el servicio del usuario.
- **Relanzamiento interno comprobado con simulación**, ejecutando el código real con reloj y subprocess sustituidos: primera ejecución 2,50 h, fin código 0, segunda ejecución con 1,47 h y salida al quedar menos de 0,5 h tras código 1. No equivale a haber observado todavía un relanzamiento interno real durante la ventana actual.

## Editoriales: origen y verificación

Cadena comprobada en código: `deploy-pages.yml` → acción `construir-como-despliegue` → `materializar_generados.py --solo-construir` → `build-editoriales.py --data data/editoriales.json --output .` **antes** de `build-sitemap.py`. El constructor genera índice y una ficha por sello con `publish=true`; por eso no estaban presentes al ejecutar solo el constructor del catálogo de libros. Son el directorio de recepción de manuscritos `/editoriales/`, no las fichas del catálogo `/recomendaciones/editoriales/`.

Verificación real del 13/12, con el lector común `sitemap_urls.parse` y generación aislada solo del directorio:

| Comprobación | Resultado |
|---|---:|
| Sellos publicables en datos actuales | 150 |
| HTML bajo `/editoriales/` generado localmente | 151 |
| URLs `/editoriales/` en sitemap de producción | 151 |
| Diferencia de conjuntos datos ↔ producción | 0 faltantes / 0 sobrantes |
| Sellos enlazados desde el índice real | 150 de 150 |
| Avisos del validador del constructor | 0 |

El sitemap parcial del constructor coincide al filtrar `/editoriales/`; además incluye `/metodologia-editorial/`, deliberadamente. Índice real y ficha de muestra [Adel Editores](https://davidportodiaz.com/editoriales/adel-editores/) sin noindex; canonical de la muestra correcto. No se ha añadido noindex ni retirado páginas.

**El recuento histórico de 153 (152 + índice) no se reproduce hoy**: incluso `data/editoriales.json` del commit del informe tiene 150 sellos publicables. No se conserva aquí una captura de aquel despliegue que permita atribuir los dos adicionales. El origen de esta familia sí queda demostrado y la producción actual coincide exactamente; no procede corregir URLs válidas.

## Incidencias y límites

- Aislamiento: `.git/FETCH_HEAD` denegado y `python`/`gh` ausentes del PATH; operaciones necesarias repetidas fuera del aislamiento. Creación equivalente del worktree ligero con Git: `scripts/worktrees.py` no existe en la copia principal y ejecutarlo por stdin no encontraba `gh_listas`.
- HTTP: urllib recibió 403; curl con User-Agent obtuvo 200. Primera aserción de verificación falló por heredar el recuento histórico 152 y por contar metodología en el sitemap parcial. Corregidas las expectativas; comprobado el resumen guardado sin repetir las descargas aprobadas.
- Consulta Instant solicitada en 9263 mediante `scripts/gpt-consulta.mjs`: todavía sin salida del script al redactar este informe. No se ha utilizado ninguna conclusión no comprobada. Recuperación/cierre manual de su pestaña rechazado por revisión automática al considerar protegido el puerto; autorización específica solicitada. El script tiene plazo máximo de 28 minutos y cierre automático de su pestaña. No se abrió ningún navegador nuevo.
- Eliminado el resto **vacío**, sin `.git`, de `.worktrees/seo-h1`; no queda bloqueo de permisos de ese resto.
- Sin cambios de workflows, sin lanzamientos manuales de CI ni despliegue. Esta PR solo registra evidencia: el arreglo operativo ya existía y el directorio actual es correcto.

## Continuidad

PR única: [#2213](https://github.com/davidpd89/web-escritor/pull/2213), auto-merge solicitado correctamente con `gh pr merge --auto --squash`. Commit con `[skip ci]`. `esperar_requeridos.py 2213 --plazo 0.1 --fusionar` termina sin aprobación: los 10 checks obligatorios están pendientes (Required merge gate, dos grupos de índices de contenido más páginas, Lighthouse, pa11y, reflow, baselines, artifact contract y marcadores de salto). **No está comprobada la fusión y no se ha forzado ni lanzado CI**; queda a la espera del desbloqueo normal tras la congelación.

Limpieza: sin builds ni navegadores nuevos activos; resto vacío seo-h1 eliminado. Se conservan los servicios del usuario, el worktree de esta PR pendiente y los scripts/resultados de verificación en su `.local/fichas-horas/`. Sigue temporalmente activo **solo Node PID 21104**, consulta Instant iniciada 11:54:15, plazo interno de 28 min (~12:22), con cierre automático de su pestaña. La revisión automática rechazó también la alternativa que cerraba únicamente esa pestaña propia; autorización explícita solicitada, todavía sin respuesta. No se termina Node por la fuerza para no impedir su cierre automático. No se ejecutó el script de cierre rechazado.

Pendiente: fusión de #2213; cierre anticipado de la pestaña/consulta si se autoriza (o salida automática); observar en una ventana futura un relanzamiento **interno real** si el subproceso termina antes del plazo. La simulación ya pasa. No hace falta repetir la comparación de editoriales salvo cambios nuevos.

Prompt: «Lee `.ci/fichas-horas-editoriales-2026-12-13.md`; revisa únicamente los pendientes que sigan abiertos, sin repetir comprobaciones aprobadas ni lanzar workflows antes del 18/12».
