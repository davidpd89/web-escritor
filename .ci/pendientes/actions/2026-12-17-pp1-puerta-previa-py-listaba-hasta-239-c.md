---
estado: "[x]"
prioridad: "normal"
tarea: "pp1: puerta_previa.py listaba hasta 239 contratos (#2425) y tardaba >10 min; delega en Actions por encima de un umbral calculado (arreglo: umbral por tiempo + --completa + test)"
pr: "#2447"
---
Problema: #2425, 239 contratos, >10 min, trabajadores sin push (h7c, h8b, b5 17/12). Arreglo: umbral = presupuesto x hilos / duración media; recorte a tocado + ANTES DE CADA PUSH; test_puerta_previa. Pendiente verificar en real tras fusionar.
  - 23/12: verificado: umbral y delegación en main (scripts/puerta_previa.py) y en uso diario de los trabajadores (norma: >50 contratos la cubre Actions).
