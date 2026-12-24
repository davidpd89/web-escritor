# Resiliencia del buscador a 390 px (24/12/2026)

Continuación tras atasco (worktree `.worktrees/resil390`, rama `fix/resiliencia-buscador-total`, sin PR previa).

## Diagnóstico
- Rojo: «Catalogue failure resilience (advisory)», schedule 51324675811 (23/12 11:48), «Enhanced search uses the complete real catalogue» a 390 px: `26032 !== 28156`.
- Causa: QA viejo, no fallo del buscador. El QA contaba libros con `estado === 'publicado'`, pero el generador cuenta `data-catalogue-total` con `en_la_web` (excluye portadas provisionales). #2843 (fusionada 24/12 01:06) pasó el QA a `enLaWeb`.
- Comprobado en real: workflow_dispatch 51500596486 sobre main e81c7ab85 (después de #2843) → **success**.

## Cambios
- `tests/test_qa_fichas_en_la_web.py`: la regla 1 (usar `en_la_web`/`enLaWeb`, no `estado`) cubre también los QA que comparan con `data-catalogue-total`, además de los que visitan fichas. Así no vuelve a entrar un QA que cuente por estado.
- Fila cerrada (borrada): `.ci/pendientes/actions/2026-12-24-catalogue-failure-resilience-advisory-ro.md` (arreglo en main y verde en real).

## Verificaciones
- `pytest tests/test_qa_fichas_en_la_web.py`: 4 passed (con `--basetemp` local: el tmp de pytest del usuario da PermissionError, es del entorno).
- Puerta corta (4 tests) 54 passed; `scripts/puerta_previa.py`: todo en verde.

## Pendiente
- NO empujado: el último run completado de «Contratos en main tras fusionar» en main (51492759848, 8b3e0bd2a, 02:35) es failure (precios/ediciones: KeyError 'offers', «La más económica»), ajeno a esto. Cuando main vuelva a verde: push de la rama `fix/resiliencia-buscador-total` (commit local), `gh pr create` y `gh pr merge --auto --squash`.
- Nada visual. Nada más de esta fila.
