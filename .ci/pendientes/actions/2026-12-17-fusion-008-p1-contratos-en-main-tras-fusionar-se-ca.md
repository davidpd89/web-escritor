---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **«Contratos en main tras fusionar» se cancela solo.** Tiene `cancel-in-progress: true…"
pr: ""
---
P1 **«Contratos en main tras fusionar» se cancela solo.** Tiene `cancel-in-progress: true`; el 17/12 hubo 6 validaciones de main canceladas seguidas.
  - Arreglo: `cancel-in-progress: false` (ADR 0009, punto 2). Tarea: c2.
  - Verificado 17/12: .github/workflows/main-contratos.yml:32 cancel-in-progress: false; ningún «Contratos en main tras fusionar» cancelado entre los últimos 100 runs de main; últimos verdes 50150494917 y 50145587245.
