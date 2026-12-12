# RAM de trabajadores · 12/12/2026

- Hecho: `scripts/ram_trabajadores.py`, manual y en modo informe por defecto; `--aplicar` requiere perfiles exclusivos explícitos. Dos muestras separadas 10 s; revalida identidad, padre, hijos, conexiones y CPU antes de terminar. No instala tareas ni cierra árboles.
- Primera muestra: Edge 50 / 4117 MiB; Claude 19 / 2087 MiB; Code 22 / 1680 MiB; Python + pythonw 15 / 1536 MiB. Working set sumado, incluye memoria compartida; no equivale a RAM física recuperable.
- Medición en reposo relativo (no se detuvo el trabajo del PC): 13/19 Claude y 42/52 Edge sin avance de CPU durante 10 s. No demuestra que una sesión esté abandonada.
- Los Claude inspeccionados usan usuario Windows DP; 14 de extensión comparten padre Code vivo. No hay marca inequívoca de samuel/portodiaz. No apareció un proceso Python ejecutando servir.py; la búsqueda se restringió a los intérpretes.
- Comprobado: 3 pruebas de seguridad aprobadas (padre vivo, PID reutilizado, actividad, hijos, red, puertos, bucles, perfiles compartidos). Informe y aplicación real: 0 candidatos, 0 cierres; no se atribuye ahorro de RAM.
- Se conservan Edge 9224/9227/9240/9261/9262/9263/9265, todos los Edge restantes (un lanzador ausente no demuestra abandono), bucles textos, tareas Windows y servicios de David. Ningún navegador propio abierto.
- Fallos: Python/gh no disponibles en aislamiento; funcionaron con ejecución elevada. El revisor exigió informe antes de aplicar; se cumplió. Instant rechazó consulta interna; consulta genérica posterior falló por timeout de interfaz y cerró su pestaña mediante el manejador del script.
- Pendiente: identificar perfiles exclusivos de trabajadores para poder liberar RAM con seguridad. No se cierran sesiones vivas solo por CPU baja. Sin esa identificación la limpieza conserva todo.
- Continuar: «Lee este informe y norma-corta.md; identifica perfiles exclusivos de los trabajadores antes de volver a aplicar el limpiador. No repitas mediciones sin un motivo nuevo».
