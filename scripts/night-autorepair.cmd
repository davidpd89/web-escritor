@echo off
rem Turno de noche: ejecuta la version de night-autorepair.py que hay en origin/main, sobre el repo vivo.
setlocal
if not defined AUTOREPAIR_REPO set "AUTOREPAIR_REPO=C:\GIT\web-escritor"
set "DIR=%LOCALAPPDATA%\web-escritor-autorepair"
if not exist "%DIR%" mkdir "%DIR%"
git -C "%AUTOREPAIR_REPO%" fetch -q origin main || exit /b 1
rem La copia instalada se quedo vieja y la vigilancia murio el 18/11 (ModuleNotFoundError cada hora): primero se trae
rem este mismo lanzador de origin/main y manda el. Sin call: no vuelve aqui
rem y el codigo de salida llega a la tarea. Sin goto, que falla con finales de linea LF.
if not defined AUTOREPAIR_FRESCO git -C "%AUTOREPAIR_REPO%" show refs/remotes/origin/main:scripts/night-autorepair.cmd > "%DIR%\lanzador-main.cmd" || exit /b 1
rem El traspaso va entre parentesis: en un "if ... & orden" el & corta el if y la orden se ejecutaria siempre,
rem tambien con AUTOREPAIR_FRESCO ya definida (el lanzador fresco se llamaria a si mismo sin fin).
if not defined AUTOREPAIR_FRESCO (
  set "AUTOREPAIR_FRESCO=1"
  "%DIR%\lanzador-main.cmd" %*
)
rem Se copian el script y todos los modulos locales que importa (tests/test_night_autorepair.py lo exige).
for %%M in (night-autorepair estado_local ci_checks turno_issues git_estado gh_listas) do (
  git -C "%AUTOREPAIR_REPO%" show refs/remotes/origin/main:scripts/%%M.py > "%DIR%\%%M.py" || exit /b 1
)
rem Pulso (scripts/pulso.py): avisa de procesos parados o sin avanzar. Va antes y encadenado con &&: si falta o
rem falla, no frena la autorreparacion ni cambia su codigo de salida, que es el de la ultima orden.
git -C "%AUTOREPAIR_REPO%" show refs/remotes/origin/main:scripts/pulso.py > "%DIR%\pulso.py" 2>nul && git -C "%AUTOREPAIR_REPO%" show refs/remotes/origin/main:config/pulso.json > "%DIR%\pulso.json" 2>nul && python "%DIR%\pulso.py" >> "%DIR%\pulso.log" 2>&1
rem Runs de commits superados que cancel-in-progress deja en cola (03/12): mismo esquema, sin tocar la salida.
git -C "%AUTOREPAIR_REPO%" show refs/remotes/origin/main:scripts/cancelar_obsoletos.py > "%DIR%\cancelar_obsoletos.py" 2>nul && python "%DIR%\cancelar_obsoletos.py" --aplicar >> "%DIR%\obsoletos.log" 2>&1
rem Una pasada viva mantiene abierto salida.log y Windows deniega abrirlo a otra: el `>>` fallaba con codigo 1 antes de
rem llegar a Python y la tarea quedaba en rojo cada hora mientras durase (11/12: 4 h, 90 min por cada IA). Quien decide
rem si hay otra pasada es el cerrojo de Python («Otra pasada sigue en marcha», codigo 0): si el log esta ocupado, esta
rem pasada escribe en salida-ocupada.log y el cerrojo responde.
set "OCUPADO="
(type nul >> "%DIR%\salida.log") 2>nul || set "OCUPADO=1"
if defined OCUPADO (
  python "%DIR%\night-autorepair.py" %* >> "%DIR%\salida-ocupada.log" 2>&1
) else (
  python "%DIR%\night-autorepair.py" %* >> "%DIR%\salida.log" 2>&1
)
