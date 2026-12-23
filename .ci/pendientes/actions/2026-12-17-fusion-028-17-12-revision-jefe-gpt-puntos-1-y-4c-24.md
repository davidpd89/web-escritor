---
estado: "[x]"
prioridad: "normal"
tarea: "17/12, revisión jefe GPT puntos 1 y 4C (#2410: seis contratos de main cancelados): rojo s…"
pr: "#2410"
---
17/12, revisión jefe GPT puntos 1 y 4C (#2410: seis contratos de main cancelados): rojo sobre base vieja apartado, rulesets desactivados/otras ramas incluidos y cancelación del run activo. Arreglo local: revalidar rojo atrasado, leer reglas activas de main y conservar run activo; regresiones reproducen los tres fallos y puerta de seis suites pasa (78 tests, 33 subtests). Tarea `fix/controlador-rojo-viejo-2026-12-17`; [informe](controlador-rojo-viejo-2026-12-17.md). Sin push: run de main [50005813074](https://github.com/davidpd89/web-escritor/actions/runs/50005813074) queued. Pendiente fusión y verificación real; no marcar resuelto todavía.
  - Falta: código y regresiones en main (scripts/merge_controller.py:77-79,151; tests/test_merge_controller.py:70-98) pero sin caso real: ver un run del controlador con rojo+behind>0 actualizado y run activo de main conservado.
  - 23/12: sin caso real posible mientras el controlador esté detenido por el ruleset (51324397692); depende de #2762.
  - 23/12: no aplica con la arquitectura vigente: el controlador en modo real solo actúa sobre PR con la etiqueta (39 pasadas seguidas «sin PR candidatas»); todas las PR van por auto-merge nativo y el ruleset de 2 checks sin strict es decisión de David (velocidad, #2762). Sin caso real posible; se cierra.
