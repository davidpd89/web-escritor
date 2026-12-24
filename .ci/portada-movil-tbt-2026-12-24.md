# Portada móvil: TBT e intro (24/12/2026)

Tarea p144 (continuación tras atasco). Repo davidpd89/web-escritor.

## Hecho
- PR 1 #2904 (fusionada): workflow manual `psi-movil-medir.yml` (PSI con `CRUX_API_KEY`, 3 pasadas y mediana; si PSI rechaza la clave, Lighthouse en el runner). Fila `rendimiento-movil/...medir-con-la-api-de-ps` borrada allí.
- PR 2 (esta): en `index.html` y `david-porto-diaz/index.html` el `src` del vídeo de la intro se asigna tras el primer pintado (`requestAnimationFrame` + `setTimeout 0`), no durante el análisis del HTML. Hasta entonces se ve el póster, igual que antes. Un `play()` previo de `v1-shell.js` queda en cola y se ejecuta al cargar. Se siguen respetando la reducción de movimiento, el ahorro de datos/2g y la intro ya vista. Hash CSP renovado en las dos páginas.
- Workflow de medición: el job marcaba fallo aunque midió bien (`grep -v` sin líneas devuelve 1 con `pipefail`); corregido con `|| true`.

## Medidas de antes (run 51585155550, 24/12 12:29 UTC, main antes del arreglo)
PSI respondió 403 (clave restringida): se midió con Lighthouse 13.9.1 en el runner de Actions.

| Página | Perf | LCP s | CLS | TBT ms (mediana) |
|---|---|---|---|---|
| portada | 98 | 1,7 | 0 | 0 |
| recomendaciones | 97 | 2,1 | 0 | 48 |
| ficha-todo-bajo-control | 100 | 1,2 | 0 | 0 |

Traza de la portada (pasada mediana): las tareas largas son «Unattributable» (215, 86, 77, 76 ms; trabajo del navegador sin script, compatible con la decodificación de media y GC) y el propio documento «/» (188 ms a 1,09 s, 97 ms a 1,43 s). Script evaluation total: solo 98 ms. **En el runner no se reproduce el TBT de 2,9 s**: con la CPU del runner, el TBT simulado es 0. El 2,9 s venía de PSI/dispositivo lento; sin clave PSI válida no se puede repetir esa medida.

## Comprobado
- `tests/mejoras-web/mw-0009-csp.py` PASS (source diferido, orden de carga, CSP coherente).
- 4 tests de antes de cada push: 58 pasan. `test_workflow_policy`, `test_workflow_secret_boundaries`, `test_workflow_claves_unicas`: 23 pasan.
- `puerta_previa.py --lista` elige 192 contratos (toca un workflow): los cubre Actions.
- Capturas a 390x844 sobre producción con el HTML nuevo inyectado (fuera del repo, en Temp/tbt/comparacion.png): el inicio (póster), el final de la intro y la portada coinciden. A 1 s y 3 s cuadran cuando el vídeo arranca; el momento de arranque varía igual antes y después por la carga del PC.

## Pendiente
- Medida de después: lanzar `psi-movil-medir.yml` cuando esté desplegado y anotar aquí la mediana.
- Clave PSI: la `CRUX_API_KEY` está restringida (403 en PSI). Para medir con PSI de verdad hace falta permitirle la API PageSpeed Insights (lo decide David).
- Si el TBT en dispositivo real sigue alto, lo siguiente es el script del documento (188 ms); no se ha tocado.
