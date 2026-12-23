@echo off
rem 23/12: recorrido movil real (qa/recorrido-bugs-movil.mjs, Pixel 7 + iPhone 13) contra la web publicada.
rem Copia qa/ de origin/main en cada arranque (el checkout principal puede estar atrasado) y usa
rem node_modules del repo por union de directorios. Informe: qa-artifacts\recorrido-bugs-movil.json aqui.
set "REPO=C:\GIT\web-escritor"
set "DIR=%LOCALAPPDATA%\web-escritor-recorrido"
cd /d "%DIR%" || exit /b 1
git -C "%REPO%" fetch -q origin main >> "%DIR%\fetch.log" 2>&1
if exist "%DIR%\qa" rmdir /s /q "%DIR%\qa"
if exist "%DIR%\scripts" rmdir /s /q "%DIR%\scripts"
git -C "%REPO%" archive refs/remotes/origin/main qa scripts/pulso.py scripts/gh_listas.py scripts/recorrido_aviso.py > "%DIR%\qa.tar" || exit /b 1
"%SystemRoot%\System32\tar.exe" -xf "%DIR%\qa.tar" -C "%DIR%" || exit /b 1
del "%DIR%\qa.tar"
if not exist "%DIR%\node_modules" mklink /J "%DIR%\node_modules" "%REPO%\node_modules" >nul
echo ==== %DATE% %TIME% >> "%DIR%\recorrido.log"
node "%DIR%\qa\recorrido-bugs-movil.mjs" publicada recorrido-bugs-movil.json >> "%DIR%\recorrido.log" 2>&1
echo salida=%ERRORLEVEL% >> "%DIR%\recorrido.log"
rem Aviso ntfy unico por ejecucion con las lineas BUG de esta ejecucion (sin aviso si hay 0); mismo envio que scripts/pulso.py.
set PYTHONIOENCODING=utf-8
python "%DIR%\scripts\recorrido_aviso.py" "%DIR%\recorrido.log" >> "%DIR%\recorrido.log" 2>&1
