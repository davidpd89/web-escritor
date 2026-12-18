# b6-buscador-dom: QA clics escritorio (2026-12-18)

- Causa -> arreglo: el buscador sin DOM quitó `const hide = !shown.has(card);` de reading-catalogue.js (ahora solo se insertan en la rejilla las tarjetas de `page`); la mutación `casilla-sin-filtrar` de qa/recorrido-clics-escritorio.mjs apunta ahora a `const page = found.slice(` -> `cards.slice(` (misma intención: la rejilla deja de respetar el filtro). La otra mutación (`sin-desactivar`) sigue encajando.
- Verificado: tests/test_qa_clics_escritorio.py + los cuatro de ANTES DE CADA PUSH + test_ensayo_carga.py: 60 passed. puerta_previa.py superó 600 s en local: la cubre Actions.
- Pendiente: que la PR #2383 salga verde en CI; no se ejecutó el recorrido real con QA_MUTAR.
