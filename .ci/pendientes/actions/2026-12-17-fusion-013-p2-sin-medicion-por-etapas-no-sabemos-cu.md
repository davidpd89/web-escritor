---
estado: "[ ]"
prioridad: "normal"
tarea: "P2 **Sin medición por etapas.** No sabemos cuánto se pierde en borrador, en la espera del…"
pr: ""
---
P2 **Sin medición por etapas.** No sabemos cuánto se pierde en borrador, en la espera del verde, en update-branch, en reintentos o en cancelados.
  - Arreglo: métricas por PR desde la timeline y los jobs por intento; lo que falte queda como «desconocido», nunca como 0. Comparar con los SLO cada día (pulso).
  - Tarea: a0m (medición) y después la tarea de métricas.
  - Falta: no existe script de métricas por etapas (timeline y jobs por intento); no comprobado el estado de la tarea a0m. Ficheros: scripts nuevo de métricas + pulso.
  - Hecho 18/12: scripts/metricas_pr.py + tests/test_metricas_pr.py (espera de runner, duración por job obligatorio, verde→fusión, total; desconocido=None). Sigue [ ] hasta fusionar la PR y comparar con los SLO en el pulso (aún no enlazado).
  - 23/12: scripts/metricas_pr.py en main, pero scripts/pulso.py no lo usa (0 menciones): falta enlazarlo al pulso y comparar con los SLO.
