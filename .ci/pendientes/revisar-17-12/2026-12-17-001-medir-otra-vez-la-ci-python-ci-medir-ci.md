---
estado: "[x]"
prioridad: "normal"
tarea: "Medir otra vez la CI: python .ci/medir-ci.py. Hipotesis: 0e fallos de Required merge gate…"
pr: ""
---
Medir otra vez la CI: python .ci/medir-ci.py. Hipotesis:  0e fallos de Required merge gate bajo de 55 % (12/22) a <25 % con el hook pre-push (.git/hooks/pre-push, automatico en todos los worktrees). Si no baja, revisar con esos datos. RESULTADO 16/12: hipotesis NO confirmada (fallos gate 24 % antes vs 28 % despues; PR con >=1 fallo 23 % vs 34 %; push->verde mediana 34 -> 166 min; cola 110 vs 9 en curso). Ver .ci/medir-ci-prepush-2026-12-16.md
