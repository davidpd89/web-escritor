---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **Espera de runner por niveles en serie** (plan → matriz → resumen): 1.888 min al día.…"
pr: "#2366"
---
P1 **Espera de runner por niveles en serie** (plan → matriz → resumen): 1.888 min al día. Es la causa nº 1.
  - Cada push lanza unos 35 jobs, y 14 duran menos de 90 s.
  - Arreglo: juntar los jobs cortos, quitar niveles y añadir un contrato con tope de jobs. Tarea: f2, en espera de #2366 y c2.
  - Falta: sin contrato de tope de jobs ni unión de jobs cortos (no hay test de máximo de jobs en tests/); tarea f2 en espera de #2366 y c2.
  - 23/12: verificado: contrato de tope de jobs/niveles en tests/test_ci_arquitectura.py; puerta real 51323123621 con 11 jobs (antes 14).
