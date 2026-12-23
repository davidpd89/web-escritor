---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **El controlador aparta PR en rojo por una base vieja.** `decidir_pr()` mira el rojo a…"
pr: "#2410, #2366"
---
P1 **El controlador aparta PR en rojo por una base vieja.** `decidir_pr()` mira el rojo antes que `behind`. Ejemplo: #2410 el 17/12 (1 commit por detrás, test_salida_qa_js ya arreglado en main).
  - Arreglo: si está en rojo y por detrás, hace update-branch; si está en rojo y al día, la aparta. Con test.
  - Tarea: c2, en espera de #2366.
  - Parche temporal: el jefe hace update-branch a mano.
  - Falta: arreglo en main (scripts/merge_controller.py:77-79, test tests/test_merge_controller.py:70) pero sin caso real: hace falta ver en un run del Controlador de fusión una PR en rojo con behind>0 que se actualice.
  - 23/12: sin caso real posible: el controlador está detenido («el ruleset no es el de config/ruleset-esperado.json», 22 fallos push en sus últimos 100 runs, p. ej. 51324397692); depende de #2762.
  - 23/12: no aplica con la arquitectura vigente: el controlador en modo real solo actúa sobre PR con la etiqueta (39 pasadas seguidas «sin PR candidatas»); todas las PR van por auto-merge nativo y el ruleset de 2 checks sin strict es decisión de David (velocidad, #2762). Sin caso real posible; se cierra.
