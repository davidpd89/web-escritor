# Hueco: test de repo completo verde con base vieja que rompe main (17/12/2026)

Tarea del jefe (17/12): averiguar por qué la puerta no detectó la rotura de #2396 y proponer una solución estructural
barata, sin update-branch en todas las PR.

## Diagnóstico (comprobado con gh)

- La puerta de #2396 (run 49928528332) arrancó el 16/12 a las 23:09. `refs/pull/2396/merge` quedó fijado en
  `4461d47`: la cabeza `e7a8f2f` fusionada con `b4d3512`, el main de esa hora.
- #2340 (00:41), #2343 (01:30) y #2351 (02:02) añadieron 3 scripts `qa/` sin el helper.
- «Contratos Python (1/3)» corrió `test_salida_qa_js` a las 02:17, con las tres ya en main, pero sobre `4461d47`, la
  fusión congelada: verde. El job final dio verde a las 03:03:49 sin checkout. El auto-merge fusionó a las 03:03:53
  (`73c05a7`).
- «Contratos en main» (49964450867) dio rojo a las 03:55: 2 fallos en `tests/test_salida_qa_js.py` por esos 3
  scripts. El arreglo, #2409, seguía abierto al escribir esto.
- Ruleset 21661257: `strict_required_status_checks_policy: false` y sin regla `merge_queue`. `merge-controller.yml`
  está en modo `sombra`.
- `main-contratos.yml` cancela la comprobación anterior: el 17/12 hubo 6 runs `cancelled` seguidos en main.

## Reproducción local

Worktree temporal disperso (ya borrado):

- `ecfe525` (el main de las 03:03) + `e7a8f2f`: 2 failed, 2 passed (0,86 s).
- `e7a8f2f` sobre su base: 4 passed.

## Propuesta

Exige tocar `required-merge-gate.yml`, así que queda solo en documento:
`docs/decisiones/0010-fusion-recalculada-antes-de-fusionar.md` (Propuesta). Un paso en el job final de la puerta:

1. `git fetch origin main`;
2. fusionar la cabeza de la PR sobre el main actual;
3. correr solo los tests que cambiaron en la PR o en main desde la base congelada, con un tope de 5 min.

Coste medido: en las últimas 40 fusiones, cada PR toca de media 1,5 ficheros de test (p50 1, p90 4). Fase 1 en
sombra durante 7 días.

## Comprobado / pendiente

- Comprobado: la cronología, el ruleset, la reproducción local y `python tests/test_lecciones.py` con el ADR nuevo.
- Pendiente (el jefe, PR de workflow):
  - `scripts/fusion_recalculada.py` y `tests/test_fusion_recalculada.py`;
  - el paso en el job final;
  - el contrato en `test_ci_arquitectura.py`;
  - la lección.
- Numeración: 0009 está en #2366, todavía abierta. Si cambia, renumerar.
