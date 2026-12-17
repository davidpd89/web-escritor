# jefe16 · bucle cerrado de bugs de la web (16/12/2026)

## Qué hay
| Pieza | Dónde |
|---|---|
| 1. Detección | `.github/workflows/bugs-web-nocturno.yml` (cron 06:30 UTC + manual) → `scripts/bugs_web.py sincronizar`. Agrupa por causa (fuente + clase + detalle sin números ni URLs; las rutas cuentan por su primera sección). Huella `<!-- bug-web:huella=… -->` en la issue: nueva = abre, persiste = actualiza, desaparece de una fuente que SÍ corrió = cierra, cerrada que vuelve = reabre. Máx. 20 causas nuevas por pasada (tope anti-falso-positivo). Fuentes: `enlaces`, `seo` (contra producción), y adaptadores `lector`/`interacciones` listos. |
| 2. Arreglo | `C:\Users\pblac\ia\cola.ps1` (copia previa: `C:\tmp\cola.ps1.bak-jefe16`): con hueco y sin otra tarea `b1-bug-*` en pendientes/en curso, toma la issue `bug-web` abierta más antigua sin asignar (salta `diseño-david`, `bug-web-atascado`, `en-cola` con PR abierta), genera `cualquiera__b1-bug-<n>.txt` con el prompt estándar y le pone `en-cola`. `en-cola` sin PR ni tarea se libera; 3 intentos en `hechas` → `bug-web-atascado`. |
| 3. Regresión | El prompt estándar exige añadir el caso al recorrido que la detectó (o test que falle sin el arreglo). Huellas cerradas que vuelven se reabren. |
| 4. Visibilidad | `bugs_web.py metricas` (abiertos, cerrados, edad media, en cola, diseño) → comentario diario en la issue fija «Métricas bug-web» + `.ci/metricas/bugs-web.json` donde se ejecute. `config/pulso.json` «cola bug-web» (`chequear_bugs_web` en `scripts/pulso.py`): avisa si los abiertos crecen 3 días seguidos (serie deducida de las fechas de las issues, sin estado aparte). |

## Primera pasada (a mano, contra producción)
- `enlaces_internos_recorrido --base publicada --max 1500`: 1500 páginas, **0 hallazgos**.
- `seo_tecnico_recorrido --base publicada --n 1200`: muestra de 1200 URLs, **0 hallazgos**.
- **Issues sembradas: 0** (producción limpia en esas muestras). Etiquetas creadas: `bug-web`, `en-cola`, `diseño-david`, `bug-web-atascado`.
- `recorrido_lector` (local) dio 88 hallazgos en 60 páginas, pero eran falsos 404 del worktree ligero (sin `recomendaciones/`): por eso **no** está en el workflow.
  Lección aplicada: la primera versión abría una issue por URL (`404 /editoriales/<slug>/`); ahora agrupa por sección (test incluido).

## Comprobado
- `tests/test_bugs_web.py` (agrupación, huella estable, crear/actualizar/cerrar/reabrir, tope, diseño-david, métricas), `tests/test_pulso.py` (3 días seguidos, bajada, estable, serie), `test_gh_listas`, `test_workflow_policy` y los 3 tests de la norma: 0 fallos.
- Camino vivo con GitHub: sincronización real (labels creadas), issue sintética #2364 creada → cerrada sola al desaparecer.
- `cola.ps1`: parser 0 errores, ASCII + LF, pasada manual real exit 0. Ruta de encolado probada en una copia aislada con la issue sintética: encola, no duplica con tarea en pendientes, libera `en-cola` y reencola si la tarea desaparece, etiqueta `en-cola` puesta. La cola real estuvo en PAUSA ~3 min durante la prueba y se reanudó.

## Pendiente (no comprobado)
- El workflow nocturno aún no ha corrido en Actions (se prueba con `gh workflow run bugs-web-nocturno.yml` tras fusionar; no lo lancé a ciegas).
- La métrica diaria en `.ci/metricas/` no se persiste en main (el workflow no empuja a main): queda en la issue de métricas; persistirla pide decidir cómo.
- Recorridos con navegador (lector, interacciones, botones, foco): necesitan `--base publicada` para entrar en la detección nocturna.
- Post-fusión: no hay PR de jefe15 con ese disparador; se puede añadir `workflow_run` cuando exista.
- Ruta de encolado con una issue real y un trabajador real: sin ejecutar (no había ninguna).
- Detección de diseño: solo `fuera-de-pantalla` se etiqueta `diseño-david` (lista `DISENO_TIPOS`); el trabajador también puede etiquetarla.

## Seguir en chat nuevo
«Repo web-escritor. Lee `.ci/jefe16-bugs-web-auto-2026-12-16.md`. Tras fusionarse la PR de jefe16, lanza `gh workflow run bugs-web-nocturno.yml`, resume el veredicto y las issues bug-web abiertas; después añade `--base publicada` a `qa/recorrido_lector.py`.»
