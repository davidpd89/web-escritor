---
estado: "[x]"
prioridad: "normal"
tarea: "Tras 18/12: postdeploy-deep-audit espere a /_release/<sha>.json 200 (hoy 8 reintentos ~42…"
pr: ""
---
Tras 18/12: postdeploy-deep-audit espere a /_release/<sha>.json 200 (hoy 8 reintentos ~42 s); medir antes cuántos 404 pasan a 200 en 3-5 min.
  - 23/12: verificado en main. qa/production-release-marker.mjs espera a /_release/<sha>.json con backoff hasta RELEASE_MARKER_DEADLINE_MS (5 min) en vez de 8 reintentos fijos
