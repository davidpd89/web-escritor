---
estado: "[ ]"
prioridad: "normal"
tarea: "P1 **Carrera entre push y `gh pr ready`.** La ejecución del push (payload con draft=true)…"
pr: "#2412"
---
P1 **Carrera entre push y `gh pr ready`.** La ejecución del push (payload con draft=true) cancela la de ready y la puerta falla con la PR ya lista. Un rerun no sirve porque reutiliza el payload. Ejemplo: #2412 el 17/12; se perdieron 25 min.
  - Arreglo: la puerta consulta el estado vivo de la PR por la API, con un contrato que lo exige. Tarea: c3.
  - Parche temporal: norma de los trabajadores de esperar 60 s entre el último push y ready.
  - Efecto secundario: devolver la PR a borrador quita el auto-merge.
  - Falta: arreglo en main (.github/workflows/ci-plan.yml:80-86 consulta el estado vivo por API) pero sin prueba real: una PR que haga gh pr ready menos de 60 s tras el push y pase la puerta. Seguir con la norma de 60 s hasta entonces.
