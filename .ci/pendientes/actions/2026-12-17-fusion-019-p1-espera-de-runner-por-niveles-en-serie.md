---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **Espera de runner por niveles en serie** (plan → matriz → resumen): 1.888 min al día.…"
pr: "#2366"
---
P1 **Espera de runner por niveles en serie** (plan → matriz → resumen): 1.888 min al día. Es la causa nº 1.
  - Cada push lanza unos 35 jobs, y 14 duran menos de 90 s.
  - Arreglo: juntar los jobs cortos, quitar niveles y añadir un contrato con tope de jobs. Tarea: f2, en espera de #2366 y c2.
  - Falta: sin contrato de tope de jobs ni unión de jobs cortos (no hay test de máximo de jobs en tests/); tarea f2 en espera de #2366 y c2.
