---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **radar-clock dejaba un job abierto hasta 110 min** esperando la CI y relanzándose."
pr: "#2415, #2397, #2408"
---
P1 **radar-clock dejaba un job abierto hasta 110 min** esperando la CI y relanzándose.
  - Arreglo: el job abre la PR con la App, activa el auto-merge y termina (30 min); el guardián cierra los radares de cualquier día. PR #2415.
  - Verificación pendiente en la primera ejecución real: PR de la App, auto-merge, CI, deploy-pages, y cierre de #2397 y #2408.
  - Falta: la primera ejecución real programada de radar-clock-refresh tras #2415 (el último run en main, 50043752710, fue por push, no por schedule): PR de la App, auto-merge, CI, deploy-pages y cierre de #2397 y #2408.
