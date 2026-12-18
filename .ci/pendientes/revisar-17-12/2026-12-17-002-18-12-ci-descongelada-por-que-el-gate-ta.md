---
estado: "[x]"
prioridad: "normal"
tarea: "18/12 CI descongelada: por que el gate tarda 42 min; docs-only sin Reflow/Pa11y/Lighthous…"
pr: "#2250, #2255"
---
18/12 CI descongelada: por que el gate tarda 42 min; docs-only sin Reflow/Pa11y/Lighthouse; merge queue para choques tipo #2250/#2255. Un cambio cada vez, con cifra previa. → 16/12 (.ci/actions-cuello-2026-12-16.md): la puerta tarda 41,5 min p50 por cola (3 etapas en serie con ~7 min de cola p50 cada una) más ~20 min de ejecución. Docs-only: el plan por job ya los saltaba, salvo por un bug (diff de dos puntos: lo que avanzó main contaba como de la PR), arreglado en PR jefe/actions-cuello. La cola de fusión es el controlador del ADR 0008 F1.
