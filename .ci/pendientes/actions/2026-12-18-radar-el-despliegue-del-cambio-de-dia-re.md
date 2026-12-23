---
estado: "[x]"
prioridad: "normal"
tarea: "Radar: el despliegue del cambio de día rehace convocatorias-escritores/ (CATALOGO_HOY) y la auditoría postdeploy usa el día de /version.json; vigilar que el próximo 00:05 despliegue deje Post-deploy deep audit en verde"
pr: "#2456"
---
Radar: el despliegue del cambio de día rehace convocatorias-escritores/ (CATALOGO_HOY) y la auditoría postdeploy usa el día de /version.json; vigilar que el próximo 00:05 despliegue deje Post-deploy deep audit en verde

Problema medido: runs 50177631658 (22:54Z) y 50184661633 (23:36Z) del 17/12, Post-deploy deep audit rojo con «diversidad-entre-piratas-2026: expired 2026-12-17». El despliegue de las 00:05 de Madrid no rehacía el radar (solo radar-clock-refresh, con PR y CI) y la auditoría comparaba con el reloj real, no con el día del despliegue.
Arreglo permanente: build-radar-opportunities.py en la cadena de materializar_generados (despliegue y auditoría), auditoría con el día de /version.json (hoy o ayer), test tests/test_radar_caducadas_dia.py con fechas fijas.
Verificación en real pendiente: tras fusionar, el siguiente despliegue de las 00:05 de Madrid debe dejar la auditoría en verde ([x] solo entonces).
  - 23/12: verificado: #2456 fusionada; Post-deploy deep audit verde en main en 5 runs seguidos (último 51297690354).
