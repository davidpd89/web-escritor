---
estado: "[x]"
prioridad: "normal"
tarea: "Pulso parado desde 11/12"
pr: "#2422"
---
**Pulso parado desde 11/12** (#2418, .ci/actions-causas-2026-12-17.md): el pulso (#1757) y los avisos de racha roja solo los lanzaba `night-autorepair.cmd`, colgado de la tarea de Windows `web-escritor-autorepair` (Disabled desde 11/12): recommendations-browser-qa 16 rojos y reading-failure-resilience 37 sin aviso. → Arreglo: `scripts/pulso.py --actions` cada hora en `empleados-latido.yml` (job `pulso`, solo gh+ntfy, sin LLM) con racha >=3 rojos en main y PR DIRTY/BLOCKED >60 min con auto-merge; contrato `tests/test_pulso.py::PulsoProgramado`. Pendiente: crear el secreto `PULSO_NTFY_TOPIC` (sin él el aviso queda en el resumen del job) y verificar en real tras fusionar (ver .ci/pulso-parado-2026-12-17.md). La tarea autorepair sigue Disabled: decisión del jefe.
  - 23/12: el pulso corre cada hora (51306649607 verde), pero PULSO_NTFY_TOPIC está vacío («sin tema de ntfy: aviso solo en el registro»): falta crear el secreto (David).
  - 23/12 19:18: creado el secreto PULSO_NTFY_TOPIC (mismo tema que RRSS); run 51404920270 del pulso en Actions verde, todo OK y sin «sin tema de ntfy».
