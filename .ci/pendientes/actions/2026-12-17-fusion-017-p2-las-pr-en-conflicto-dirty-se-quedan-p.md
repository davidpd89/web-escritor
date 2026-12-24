---
estado: "[ ]"
prioridad: "normal"
tarea: "P2 **Las PR en conflicto (DIRTY) se quedan paradas** sin que nadie las vea. Tarea: h1 (sa…"
pr: "#2452"
---
P2 **Las PR en conflicto (DIRTY) se quedan paradas** sin que nadie las vea. Tarea: h1 (samuel). Pendiente: convertirlo en detección automática en el pulso.
  - Falta: scripts/pulso.py no detecta PR en conflicto (DIRTY) ni lo hace ningún workflow; detección automática por hacer (tarea f3).
  - Hecho en PR #2452: `pr_dirty` en scripts/pulso.py avisa con número y rama de PR no borrador en DIRTY dos vueltas seguidas. Sigue `[ ]` hasta verificar un aviso real tras fusionar.
  - 23/12: pr_dirty corre cada vuelta del pulso (empleados-latido, 51306649607 y 3 anteriores: «ninguna PR en DIRTY»); falta ver un aviso real con una PR DIRTY.
  - 24/12: sigue abierta; pr_dirty en scripts/pulso.py de main y el latido verde (14 schedule en 3 días, último 51459461958), sin aviso real de PR DIRTY todavía.
