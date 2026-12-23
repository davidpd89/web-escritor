---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **Validación sobre una base vieja.** Una PR se valida contra un main que ya ha cambiad…"
pr: "#2396"
---
P1 **Validación sobre una base vieja.** Una PR se valida contra un main que ya ha cambiado. Ejemplo: #2396, un test de repo completo que pasaba en la fusión congelada y fallaba con el main actual.
  - Arreglo permanente (ADR 0008): controlador de fusión en serie en modo real y, después, strict en el ruleset.
  - Tareas: c2 (arreglar el controlador), después controlador en modo real y después la PR de strict. Las dos últimas aún sin tarea; crearlas al fusionarse c2.
  - Verificación: 0 PR fusionadas con rojo en main en 7 días.
  - Falta: ruleset de main sigue con strict_required_status_checks_policy=false (rules/branches/main, 17/12) y no hay tarea para la PR de strict; el controlador ya está en modo real (variable MERGE_CONTROLLER_MODO=real). Ficheros: ruleset de main (config/ci-arquitectura o script de ruleset). Después, 7 días con 0 PR fusionadas en rojo.
  - 23/12: sigue: ruleset de main con strict_required_status_checks_policy=false (rules/branches/main); controlador detenido por ruleset distinto del esperado (run 51324397692), lo trata la PR #2762 abierta.
  - 23/12: no aplica con la arquitectura vigente: el controlador en modo real solo actúa sobre PR con la etiqueta (39 pasadas seguidas «sin PR candidatas»); todas las PR van por auto-merge nativo y el ruleset de 2 checks sin strict es decisión de David (velocidad, #2762). Sin caso real posible; se cierra.
