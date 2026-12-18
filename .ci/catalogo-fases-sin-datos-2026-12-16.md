# Catálogo: tiempos por fase de render_outputs, sin datos de CI todavía (16/12/2026)

PR #2390, rama `jefe18/catalogo-check-rapido`, worktree `C:\GIT\we-wt-ci-rapido`, HEAD `63537d50ad7` (instrumentación por fase).

## Qué se hizo
- He esperado 20 min (el tope de la tarea, con un script que consultaba el job cada 60 s) a que el job `content-indexes (catalogo)` (run 49853031618, job 153647593999) terminara. Terminada la espera seguía en **queued**. El otro run «Check content indexes» de la misma SHA (49853024457) también sigue en cola.
- No hay tiempos por fase reales, así que **no he optimizado nada**: la tarea pide hacerlo con los números de CI.
- He revisado el candidato: `similar_authors` (scripts/build-reading-catalogue.py:3203) ya reutiliza `similar_model` (cacheado por data/books). Por autor sigue siendo O(autores) intersecciones de sets, con dos llamadas por ficha de autor (~810² × 2 ≈ 1,3 M). Si la fase «fichas de autor» domina, la idea es un índice invertido género→autores y puntuar solo a los autores que comparten algún género, manteniendo el orden de suma `sorted(shared)` y el `round(..., 9)` para que el hash salga igual.

## Verificaciones
- Ninguna sobre el código: no hay cambios de código.

## Fallos / notas
- Los checks obligatorios en rojo vienen del borrador (ADR 0008 F2), no de un fallo del código.
- No he hecho push: el informe va en un commit local. Un push solo con el informe volvería a lanzar «Check content indexes» y el run en cola perdería su sitio.

## Pendiente
1. Cuando termine el job, leer las líneas de fase: `gh api repos/davidpd89/web-escritor/actions/jobs/153647593999/logs | grep '\[render_outputs\]'`. También salen en el resumen del paso.
2. Optimizar la fase dominante y añadir un test de igualdad de hash sobre `tests/reading_muestra.py` (antes y después de render_outputs).
3. Puerta local, push (que incluya este commit), `gh pr ready 2390` y `gh pr merge 2390 --auto --squash`.
