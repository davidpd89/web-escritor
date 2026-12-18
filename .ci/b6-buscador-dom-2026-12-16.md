# b6-buscador-dom: QA clics escritorio (2026-12-18)

- Causa -> arreglo: el buscador sin DOM quitó `const hide = !shown.has(card);` de reading-catalogue.js (ahora solo se insertan en la rejilla las tarjetas de `page`); la mutación `casilla-sin-filtrar` de qa/recorrido-clics-escritorio.mjs apunta ahora a `const page = found.slice(` -> `cards.slice(` (misma intención: la rejilla deja de respetar el filtro). La otra mutación (`sin-desactivar`) sigue encajando.
- Verificado: tests/test_qa_clics_escritorio.py + los cuatro de ANTES DE CADA PUSH + test_ensayo_carga.py: 60 passed. puerta_previa.py superó 600 s en local: la cubre Actions.
- Pendiente: que la PR #2383 salga verde en CI; no se ejecutó el recorrido real con QA_MUTAR.

## Presupuesto catalogue-runtime (2026-12-18)

- Causa -> arreglo: tras el merge de main el catálogo medía 165003 B > 163840 (run 50211438533). Recortados 454 B (alias `localCards`/`original` muertos, líneas en blanco y comentarios nuevos): 164550 B, aún 710 B sobre el tope. Como Card/elementOf son función nueva, se sube el límite en `data/performance-budgets.json` (el .ci/performance-budget.json es salida generada y está ignorado) a 167936 (+4 KiB), con justificación en su nota. Medido: 164545 B / límite 167936.
- Verificado: check-performance-budgets (catalogue-runtime OK; catalogue-html falla en local solo por no haber artefacto construido), 4 tests ANTES DE CADA PUSH + test_qa_clics_escritorio (57 passed), test-busqueda-iniciales.mjs. check-asset-versions no se ejecutó (reconstruye todo; ?v=98 ya subido por la PR).
