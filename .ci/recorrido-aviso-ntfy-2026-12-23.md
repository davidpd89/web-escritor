# Recorrido móvil → aviso ntfy (23/12/2026)

- Cambios: `scripts/recorrido_aviso.py` (lee la última ejecución de `recorrido.log` tras el separador `====`, agrupa las líneas `BUG <gravedad> <id>:` sin duplicar por dispositivo, ordena por gravedad y envía UN aviso con `ntfy()` de `scripts/pulso.py`: mismo tema/entorno, sin tema nuevo ni secreto; con 0 BUG no envía; `--seco` imprime sin enviar). `scripts/recorrido-bugs-movil.cmd` (CRLF conservado) extrae también pulso.py, gh_listas.py y el aviso de origin/main y lo invoca tras `salida=`. Test: `tests/test_recorrido_aviso.py`.
- Comprobado: 6 tests nuevos + test_pulso (78 passed); prueba en seco con log de ejemplo; ejecución real de una copia aislada (3 ficheros) sin tema → «sin tema de ntfy: solo registro» (no se envió ningún aviso real); .cmd 20 CRLF / 20 LF.
- Fallos: 3 errores de setup en `tests/test_gh_listas.py::ExistingPrTest` en el worktree parcial (no tocado por este cambio). Puerta previa no ejecutada en local: la cubre Actions.
- Pendiente: primer recorrido real de las 07:20 tras fusionar; el aviso solo actúa cuando scripts/ de origin/main lo contenga.
