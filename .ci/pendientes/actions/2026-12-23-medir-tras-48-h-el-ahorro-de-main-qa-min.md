---
estado: "[ ]"
prioridad: "normal"
tarea: "Medir tras 48 h el ahorro de main-qa (minutos de runner de Reflow/Pa11y/Lighthouse/Recommendations y cola de Deploy Pages) y añadir content-index-check y visual-regression a config/qa-main.json cuando entre #2741"
pr: "#2758"
---
Estimado: ~1.000 min/día menos (Reflow 16 runs/día -> como mucho 7; Pa11y 22 -> 7; Recommendations 23 -> 9; resto por despliegue en verde, 28/día, en vez de por push, 57/día). Verificar en real: resumen de main-qa con LANZA/no y Deploy Pages sin cola detrás de la QA.
