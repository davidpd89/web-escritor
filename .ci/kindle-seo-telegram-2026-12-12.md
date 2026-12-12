# Informe: PR #2168, fichas SEO y ciclo Telegram (12/12/2026)

## PR #2168 (Prueba Kindle Unlimited / Audible)
- Rojo real: «Humo del catálogo», `Comprar fuera de la primera pantalla a 320px: 923 > 900`. Causa: el bloque de enlaces de prueba iba encima del botón Comprar.
- Arreglo: `format_box(..., trial=False)` en la ficha y `trial_links(...)` añadido debajo del botón. Commit af166536a75.
- Comprobado: `tests/test_reading_formats.py` 10/10; los 10 obligatorios en verde (`esperar_requeridos.py`); fusionada 2026-12-12 20:27Z. Worktree `kindle-audible-pruebas` borrado.
- Comprobado con Edge temporal (puerto 9660, perfil temporal, sin extensiones, cerrado): `amazon.es/kindleunlimited?tag=...` redirige a `/kindle-dbs/hz/subscribe/ku?tag=...` y conserva el tag (200).
- Nota: `tests/test_reading_catalogue_navigation_ux.py` falla en el worktree por «portada local inexistente» (assets locales); es del entorno, no del cambio.

## Fichas SEO (tarea-seo4)
- `bucle_fichas.py` (local, fuera del repo: `C:\GIT\wt-textos-bucle\.local\reading-texts\`, lo lanza `bucle.py` a las 00:05): hacía una sola pasada con ventana x0,6 (reparto con editoriales que ese bucle ni lanza) y terminaba tras ~14,4 h (14:31, código 0).
- Cambio hecho: ventana completa y relanzado mientras queden >= 0,5 h, con pausa de 2 min (15 si falla rápido). Copia previa: `bucle_fichas.py.bak-1212`. Sintaxis OK.
- NO verificado: la reanudación en `bucle_fichas.log`. El lanzamiento de prueba (usa el Edge 9261) fue denegado por el clasificador de permisos; se comprobará al arrancar de las 00:05 del 13/12.
- 153 `/editoriales/`: no son un error. Son 150 fichas de `data/editoriales.json` + índice, generadas por `scripts/build-editoriales.py` y ya versionadas en `editoriales/`. La comparación de sitemap anterior no ejecutó ese builder. Sin cambios.

## Telegram posterior a #2107 (fusionada 11/12 11:54Z)
Workflow `reading-telegram-publish.yml`, 9 ejecuciones desde entonces, todas success: 8 `schedule` + 1 `workflow_dispatch`. Ciclos 12/12: 01:26–06:33Z `waiting {}` (8 ciclos); 10:25Z `ok {"sent": 46}`, pendientes de verificar 0, excluidos 0.

## Pendiente
- Verificar en `bucle_fichas.log` que tras 00:05 del 13/12 se relanzan pasadas.
- Procesos temporales: Edge 9660 cerrado; no queda nada del agente activo.
