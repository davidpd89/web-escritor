---
estado: "nota"
prioridad: "normal"
tarea: "Visual regression rojo en main 2 runs (51349944083, 51351734713): #2774 (un solo azul y titulos, diseno aprobado) cambio 21 de 24 baselines y se fusiono sin recapturarlas (su informe lo dejaba pendiente). Arreglo: baselines recapturadas en CI (run 51361039716) y commiteadas. Permanente pendiente: un cambio de CSS transversal deberia recapturar baselines en la misma PR (contrato o paso del plan)."
pr: ""
---
Visual regression rojo en main 2 runs (51349944083, 51351734713): #2774 (un solo azul y titulos, diseno aprobado) cambio 21 de 24 baselines y se fusiono sin recapturarlas (su informe lo dejaba pendiente). Arreglo: baselines recapturadas en CI (run 51361039716) y commiteadas. Permanente pendiente: un cambio de CSS transversal deberia recapturar baselines en la misma PR (contrato o paso del plan).
  - Permanente: guardia en el check obligatorio Marcadores de salto de CI (scripts/baselines_guardia.py) + recaptura del bot (baselines-pr.yml). Falta verlo en real con la primera PR de CSS tras fusionar. Informe .ci/css-global-baselines-2026-12-23.md
  - 24/12: 14 rojos en main 23/12 11:23-16:27 (último 51381723003), desde entonces 75 verdes; sigue abierta hasta ver la guardia con una PR de CSS real.
