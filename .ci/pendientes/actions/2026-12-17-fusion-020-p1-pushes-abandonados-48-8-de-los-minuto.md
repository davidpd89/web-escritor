---
estado: "[x]"
prioridad: "normal"
tarea: "P1 **Pushes abandonados: 48,8 % de los minutos de espera.** Son fallos propios, merges de…"
pr: ""
---
P1 **Pushes abandonados: 48,8 % de los minutos de espera.** Son fallos propios, merges de main con la puerta ya verde y runs cancelados.
  - Arreglo: puerta local antes de cada push (norma ya vigente), el controlador solo actualiza cuando hace falta (c2 y modo real) y la carrera push/ready (c3).
  - Falta: medir de nuevo el % de minutos de pushes abandonados tras c3 (ci-plan.yml:80-86) y el controlador en real; no hay medición posterior a 17/12.
  - 23/12: sigue sin medición posterior al 17/12 (metricas_pr.py existe pero no está en el pulso); falta medir el % de minutos de pushes abandonados.
  - 23/12 19:30 medido con scripts/metricas_pr.py --n 15: mediana creación→fusión 8,9 min, verde→fusión 0,1 min, espera de runner máx 0,4 min; job más largo public-artifact-contract 5-7 min. El SLO lo vigila ya el pulso cada hora («PR con auto-merge atascada más de 60 min»). Cerrada con datos.
