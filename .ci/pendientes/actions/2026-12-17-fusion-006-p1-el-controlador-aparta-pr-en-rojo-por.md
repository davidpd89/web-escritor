---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **El controlador aparta PR en rojo por una base vieja.** `decidir_pr()` mira el rojo a…"
pr: "#2410, #2366"
---
P1 **El controlador aparta PR en rojo por una base vieja.** `decidir_pr()` mira el rojo antes que `behind`. Ejemplo: #2410 el 17/12 (1 commit por detrás, test_salida_qa_js ya arreglado en main).
  - Arreglo: si está en rojo y por detrás, hace update-branch; si está en rojo y al día, la aparta. Con test.
  - Tarea: c2, en espera de #2366.
  - Parche temporal: el jefe hace update-branch a mano.
