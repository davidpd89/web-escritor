---
estado: "[x]"
prioridad: "normal"
tarea: "Strict en el ruleset solo cuando el controlador esté en modo real y los auto-merge nativo…"
pr: ""
---
Strict en el ruleset solo cuando el controlador esté en modo real y los auto-merge nativos estén vacíos.
  - 23/12: SIGUE. El ruleset tiene strict_required_status_checks_policy=false (gh api); activarlo es decisión del jefe o de David
  - 23/12: decidido no activar strict: el ruleset de 2 checks sin strict es decisión de David por velocidad (#2762); con auto-merge nativo, strict obligaría a actualizar cada PR tras cada fusión.
