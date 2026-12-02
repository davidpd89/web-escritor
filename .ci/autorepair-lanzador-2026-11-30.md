# Vigilancia local (autorreparación) parada del 18/11 al 30/11

- Causa: la copia instalada de `night-autorepair.cmd` (14/11) lista los módulos a copiar; `turno_issues` y `gh_listas` llegaron después. Cada hora `ModuleNotFoundError`, sin aviso (tarea con resultado 1).
- Arreglo por clase: la copia instalada trae el lanzador de `origin/main` y cede el control. Prueba real en Windows con una copia vieja y un módulo nuevo, en LF y CRLF, argumentos y código de salida.
- Comprobado: `test_night_autorepair` en local. Pendiente: siguiente pasada horaria.
- Aparte (solo equipo): `wt-amazon-audit` bloqueado por un `index.lock` vacío del 18/11.
