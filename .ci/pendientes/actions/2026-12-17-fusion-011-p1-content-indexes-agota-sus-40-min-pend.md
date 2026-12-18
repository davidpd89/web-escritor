---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **`content-indexes` agota sus 40 min.** Pendientes de los datos de a0m (`.ci/actions-c…"
pr: ""
---
P1 **`content-indexes` agota sus 40 min.** Pendientes de los datos de a0m (`.ci/actions-causas-2026-12-17.json`) antes de crear la tarea.
  - Falta: sin datos de a0m (.ci/actions-causas-2026-12-17.json) para decidir; hoy el job grupo tiene timeout 50 min (content-index-check.yml:56). No comprobado si algún grupo sigue agotando el tiempo.
  - Medido 18/12 con scripts/metricas_pr.py (últimos 30 PR fusionadas): content-indexes duración máx / mediana en min: catalogo 23,4 / 5,9; general 29,4 / 6,8; paginas 25,1 / 7,2. Ningún timeout (límite 50), ningún job no verde, grupos equilibrados. Cerrada sin tocar el workflow. a0m no está en main (sin actions-causas-2026-12-17.json).
