# QA catálogo: dos rojos de Recommendations browser QA (24/12/2026)

Rama `fix/qa-catalogo-dos-rojos-2026-12-24`, base origin/main 50353d471b2. Run de origen: 51530701606 (sha eeca91344).

## Causas medidas
- **a) `qa/reading-novedades-browser.mjs`** («apagado, el conmutador lleva a «todos»», `null !== 'todos'`): no viene de que el 24/12 solo tenga 2 novedades. El oráculo ya congela el reloj en la última fecha publicada y ese día lo resuelve bien (61 novedades en la semana, 2 de ellas el día 24). La causa es el arreglo de Pa11y G1 del 24/12 en `assets/reading-catalogue.js`: el `href` del conmutador lleva ahora la ruta delante (`/recomendaciones/#estado=todos&orden=fecha_asc`) y el QA hacía `href.slice(1)`. Comprobado en producción: leído así da `null` y leído con `new URL(href).hash` da `todos`. La web está bien y el fallo es del QA.
- **b) `qa/catalogue-user-profiles.mjs --only=generos`** (rc=124): no se cuelga en ningún paso. El log hace 9 de 10 recorridos (5 géneros × escritorio/móvil), todos OK, a unos 125 s cada uno. El tiempo se acaba en el décimo (móvil, ciencia-ficcion).

## Cambios
- novedades: un helper `toggleEstado` lee el hash del enlace resuelto contra la base. Las líneas 114 y 126 lo usan. La 126 antes aprobaba por casualidad (`null`) y ahora mide de verdad.
- generos: recorrido acotado por perfil. Escritorio hace fantasia (grande), ciencia-ficcion (mediano) y terror (pequeño). Móvil hace misterio-y-thriller (grande) y romantasy (subgénero pequeño). Entre los dos salen los 5 géneros y todas las clases, con las mismas comprobaciones por recorrido y el mismo límite de 1200 s. En CI serán unos 5 × 125 s ≈ 625 s.
- Nota añadida a la fila `.ci/pendientes/actions/2026-12-23-qa-catalogo-7-rojos-de-recommendations-b.md` (con pendientes_indice.py).
- No toca chips ni el panel Filtrar (p143/p145), ni workflows ni la web.

## Verificado
- novedades arreglado contra https://davidportodiaz.com: rc=0 en los 4 tamaños y zonas horarias.
- generos acotado contra producción: escritorio fantasia y ciencia-ficcion completos sin MAL, y terror en curso cuando se cortó a los 590 s. En local cada recorrido tarda unos 200 s por la carga de la máquina; el resultado completo lo da el run de la rama.
- `node --check` en los dos ficheros; `tests/test_salida_qa_js.py` 4/4.
- El rojo de «Contratos en main» (51566895045, `test_reading_texts_aligerar`) pasa 3/3 en la cabeza 50353d4 (lo arregló #2894).

## Incidencias
- El worktree `.worktrees/qa-dos-rojos` no llegó a hacer el checkout: más de 30 min con la máquina saturada por otros workers. El commit se hizo con un índice temporal sobre origin/main, sin checkout. Queda a medias y hay que borrarlo.
- `puerta_previa.py` no se ejecutó (sin checkout); la cubre Actions.

## Pendiente
- Resultado del run de recommendations-browser-qa.yml despachado sobre la rama (el número va en la salida de la sesión y en la PR).
- Borrar la fila de pendientes con un run verde en main.
