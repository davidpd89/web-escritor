---
estado: "[x]"
prioridad: "alta"
tarea: "Cron de Deploy Pages perdido (23/12): */30 no saltó de 11:30 a 13:40 ni hasta las 15:25 tras quitar el push (#2759); producción atrasada hasta despacho a mano (runs 51333834514, 51368290024)"
pr: "#2783"
---
Problema medido: tras #2759 (11:23 UTC) ningún run schedule de Deploy Pages; main 124 min sin desplegar a las 15:25. Arreglo permanente: cron a 17,47 (fuera de :00/:30, donde GitHub pierde schedules) y comprobación relanzar_despliegue en scripts/pulso.py (tarea web-escritor-pulso, cada hora): si main va por delante del último éxito >45 min y nada en vuelo, gh workflow run + ntfy, máx. 1/h. Contrato: tests/test_pulso.py::RelanzarDespliegue y tests/test_reading_dia_despliegue.py. [x] cuando se vea en main un run schedule a :17/:47 o un relanzamiento del pulso. Informe: .ci/deploy-cron-perdido-2026-12-23.md
  - 23/12 19:20: tras #2783 tampoco salta el cron 17,47 (ningún schedule de Deploy Pages desde las 03:13; los demás workflows sí). La red del pulso no relanzaba: pulso.py moría en print con '→' (cp1252). Arreglo: reconfigure utf-8 en main() + test_pulso_consola_cp1252; PYTHONUTF8=1 de usuario en el PC.
  - 23/12 19:30: el pulso local relanzó solo el deploy por cron perdido (main 15ad2b9 sin desplegar); #2801 con actions: write.
