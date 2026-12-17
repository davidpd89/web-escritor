---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **Validación sobre una base vieja.** Una PR se valida contra un main que ya ha cambiad…"
pr: "#2396"
---
P1 **Validación sobre una base vieja.** Una PR se valida contra un main que ya ha cambiado. Ejemplo: #2396, un test de repo completo que pasaba en la fusión congelada y fallaba con el main actual.
  - Arreglo permanente (ADR 0008): controlador de fusión en serie en modo real y, después, strict en el ruleset.
  - Tareas: c2 (arreglar el controlador), después controlador en modo real y después la PR de strict. Las dos últimas aún sin tarea; crearlas al fusionarse c2.
  - Verificación: 0 PR fusionadas con rojo en main en 7 días.
