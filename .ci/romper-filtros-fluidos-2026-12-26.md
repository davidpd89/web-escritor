# Intentar romper #3216 (filtros fluidos) — 26/12/2026

Rama local `qa/romper-filtros-fluidos` (worktree `.worktrees/romper-filtros`), 1 commit sobre origin/main (b3c12898fe3,
ya con #3216 fusionada a las 14:12). **Sin empujar**: el último «Contratos en main tras fusionar» completado está en rojo
(run 51953505284) y en la cabeza de main siguen cayendo `test_salida_qa_js.py` y `test_qa_servidores_rutas_publicas.py`
(los arregla #3222, abierta). Cuando main esté verde: `git push -u origin qa/romper-filtros-fluidos` y PR contra main con
«NO FUSIONAR: la revisa el jefe».

## Fallo real encontrado y arreglado
- «Sagas» con «Incluir próximamente» vuelto a poner a mano: marcar Sagas (lo enciende), apagarlo y volver a encenderlo
  a mano, desmarcar Sagas → lo apagaba (seguía contando como suyo). Ahora `sagaLeft()` lo suelta si el campo deja de ser
  «todos». Prueba: `tests/test-catalogo-carga-diferida.mjs` (falla con la lógica anterior en «apagado y vuelto a poner a mano»).
  Antes/después en el navegador (PC y móvil, rama servida en local): paso 10 `conmutador=false` → `true`; pasos 1-9 iguales
  (con Próximamente ya puesto antes de Sagas no se apagaba ni antes).

## Probado sin fallos (proxy local: 8791 publicada, 8792 hub de la rama, misma versión f268040806a33d16)
- `qa/primer-toque-paridad.mjs` contra la publicada: PARIDAD OK (6 pasos, sin errores).
- `qa/carga-filtros-paridad.mjs` 8791 frente a 8792: 23 pasos iguales en móvil y PC salvo las casillas de «Edición»
  (esperado). Carga: 9.918 → 3.694 nodos, 1.557 → 0 casillas de Amazon, mercado tras `load`.
- Recorridos (oráculo: el estado final = abrir su dirección en limpio), móvil 4G lento + CPU 4x, móvil normal y PC:
  tocar antes de cargar (también con deviceMemory 1 y saveData), tres seguidos, marcar y quitar a los 300 ms, panel con
  cuatro casillas, Kindle/Audiolibros con Novela, página 2 y atrás, enlace con filtros y `pagina=3`, red cortada tras
  tocar, teclado (Espacio, Tab, Enter, Shift+Tab: el foco pasa al chip o al primer género, nunca a `body`), «Edición»
  (621 todas, 411 especial, 555 con dos tipos), trozos de tarjetas en 404 (salen de su página).
- Móvil lento, Novela antes de cargar: marca a 0,38 s y lista a 6,1 s con un solo aviso (publicada: aviso apagado y
  encendido, cascada 3 s después de la lista). Enlace compartido: lista y cascada juntas a 10,9 s (publicada: 48
  tarjetas vacías a 10,6 s y cascada a 16,9 s). Quitar Novela a los 300 ms: el chip ya existe y vuelve a 23.422 sin
  enseñar la lista de Novela (publicada: no se puede deshacer hasta 5,5 s).
- `shards()` frente a `catalogue_card_files` con 400 libros sintéticos (111 sin ruta, atributo vacío o ausente): iguales.

## Visto y no tocado
- Sin red, las tarjetas que faltan se quedan con solo el título hasta el siguiente repintado (respaldo previo a #3216).
- Vista Kindle/Audiolibros: la cascada enseña 2-3 s los recuentos de todos los formatos antes de los de la vista.
- `check-runtime-scoping.py` (>10 min, recorre el árbol publicado) y los 212 contratos de la puerta: los cubre Actions.

Scripts de QA de esta sesión (fuera del repo): `C:/tmp/romper-qa/recorridos.mjs`, `shards_sin_ruta.py`; hub en `C:/tmp/romper-hub`.
