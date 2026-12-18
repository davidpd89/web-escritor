# Controlador de fusión: exclusión `no-fusionar` (2026-12-17)

## Cambios
- `scripts/merge_controller.py`: `es_candidata` devuelve None si la PR lleva `no-fusionar` (gana a `ready-to-merge` y al auto-merge en sombra). `decidir` añade una acción informativa `excluir` (con motivo) por cada PR vetada que lo habría pedido. Las ramas `automation/*` siguen siendo candidatas.
- Tests de regresión en `tests/test_merge_controller.py` (veto, motivo, rama automation).
- Etiquetas creadas: `no-fusionar` y `ready-to-merge` (esta no existía). `no-fusionar` puesta en #2345 y #2331.

## Verificaciones
- pytest test_merge_controller, test_ci_arquitectura y los de ANTES DE CADA PUSH: 99 passed.
- `puerta_previa.py`: pasó de 600 s en local y se paró; la cubre Actions.

## Pendiente
- Etiquetado de PR con auto-merge y run del controlador: ver sección final (se completa tras el run).
- Fila de pendientes: el controlador aún leía solo `ready-to-merge`; hallazgo: faltaba la etiqueta en el repo y nada excluía #2345/#2331.

## Etiquetado y run del controlador (18/12 00:4x UTC)
- `ready-to-merge` puesta en las PR no borrador, sin `no-fusionar` y con auto-merge: #2457 #2456 #2455 #2454 #2453 #2421 #2418 #2383 #2375 #2370 #2356.
- Run 50194796264 (mío): cancelado, lo sustituyó otro dispatch en la cola de concurrencia. Se leyeron los dos runs reales siguientes (success):
  - 50194378270: `actualizar #2356` (rojo sobre base vieja: revalidar) → ok.
  - 50195112850: `esperar #2356` (checks pendientes) → sin acción.
- Decisiones correctas: la más antigua, en serie, una sola acción. Sin decisiones incorrectas; modo real se mantiene. Esos runs usan el código de main (sin el veto aún, que llega con #2457); #2345 y #2331 no llevan `ready-to-merge`, así que no se vieron afectadas.
- Pendiente: que #2457 pase CI y se fusione; después comprobar en un run real que sale `excluir` si una PR vetada pide fusión.
