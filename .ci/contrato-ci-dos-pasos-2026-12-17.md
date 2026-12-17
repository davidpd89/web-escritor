# Contrato CI: cambio de política en dos PR (17/12/2026)

## Problema medido
- PR #2426 (ci/jefe15b-quitar-qa-pesada-pr, ADR 0009) falla en «Comprobaciones previas» (run 50007986294,
  job 154166635600): la puerta ejecuta `tests/test_ci_arquitectura.py` de main contra la PR y exigía
  `github.event_name == 'pull_request'` en `cancel-in-progress`. Intencionado, pero bloquea todo cambio legítimo de política.

## Cambio (esta PR, rama ci/arquitectura-acepta-qa-sin-pr)
- `tests/test_ci_arquitectura.py`: `test_la_qa_pesada_corre_en_main_coalescente_y_de_noche` acepta
  (a) con `pull_request` y cancel condicionado a PR, o (b) sin `pull_request`, cancel false/ausente, grupo sin PR;
  en ambos exige push a main + schedule + grupo 'main'/'noche'. Regla de dos PR en docstring de la clase y mensajes.
- ADR 0009: sección «Cambio de política de CI en dos PR».

## Verificado
- `CI_ARQ_ROOT=. python tests/test_ci_arquitectura.py` (estado a): 9 OK.
- Mismo test contra `.github` + `config` de origin/ci/jefe15b-quitar-qa-pesada-pr (estado b): 9 OK.
- Mutación (b con cancel true): falla con la regla en el mensaje.

## Fila de pendientes (scripts/pendientes_indice.py no existe en main)
- [ ] actions | contrato CI de main bloquea cambios legítimos de política: patrón dos PR | problema: #2426 run
  50007986294 | arreglo permanente: test acepta antiguo y nuevo (esta PR) + regla en ADR 0009 | tarea: fusionar esta PR,
  luego relanzar/actualizar #2426; después, PR opcional que retire el estado (a) del contrato.

## Pendiente
- CI de esta PR (la sigue el jefe). #2426 no tocada: necesita update-branch tras fusionar esta.
- DIRTY por #2428 en test_ci_arquitectura.py; resuelto conservando ambos.
