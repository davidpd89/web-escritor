---
estado: "[ ]"
prioridad: "normal"
tarea: "P2 **Las PR en conflicto (DIRTY) se quedan paradas** sin que nadie las vea. Tarea: h1 (sa…"
pr: "#2452"
---
P2 **Las PR en conflicto (DIRTY) se quedan paradas** sin que nadie las vea. Tarea: h1 (samuel). Pendiente: convertirlo en detección automática en el pulso.
  - Falta: scripts/pulso.py no detecta PR en conflicto (DIRTY) ni lo hace ningún workflow; detección automática por hacer (tarea f3).
  - Hecho en PR #2452: `pr_dirty` en scripts/pulso.py avisa con número y rama de PR no borrador en DIRTY dos vueltas seguidas. Sigue `[ ]` hasta verificar un aviso real tras fusionar.
