---
estado: "nota"
prioridad: "normal"
tarea: "Regla de David (17/12): cada problema detectado se apunta aquí con cifras, causa y **arre…"
pr: ""
---
Regla de David (17/12): cada problema detectado se apunta aquí con cifras, causa y **arreglo permanente** (contrato, test, workflow o método automático), no con un parche. Una fila se marca `[x]` solo cuando ese arreglo está **en main** y se ha **verificado** en una ejecución real. Los parches temporales se anotan como tales, junto a la tarea que los sustituye. Cada informe en `.ci/` con un hallazgo de CI añade o actualiza su fila.
Síntoma global: un cambio mínimo tarda unas 3 h en fusionar. Objetivos (SLO, revisión GPT del 17/12):
  - 24/12: fusionadas aquí las notas 002 (SLO lista→verde p50 ≤25 min, p90 ≤45 min), 003 (verde→fusión p50 ≤5 min, p90 ≤15 min), 004 (análisis en .ci/actions-gpt-revision-2026-12-17.md) y 018 (medición a0m #2418: último push→fusión p50 46/p90 211 min; 23/12 metricas_pr.py: creación→fusión mediana 8,9 min).
