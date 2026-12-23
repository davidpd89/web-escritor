@echo off
rem 23/12: recorrido movil real (qa/recorrido-bugs-movil.mjs, Pixel 7 + iPhone 13) contra la web publicada.
rem Copia qa/ de origin/main en cada arranque (el checkout principal puede estar atrasado) y usa
rem node_modules del repo por union de directorios. Informe: qa-artifacts\recorrido-bugs-movil.json aqui.
set "REPO=C:\GIT\web-escritor"
set "DIR=%LOCALAPPDATA%\web-escritor-recorrido"
cd /d "%DIR%" || exit /b 1
git -C "%REPO%" fetch -q origin main >> "%DIR%\fetch.log" 2>&1
if exist "%DIR%\qa" rmdir /s /q "%DIR%\qa"
git -C "%REPO%" archive refs/remotes/origin/main qa > "%DIR%\qa.tar" || exit /b 1
"%SystemRoot%\System32\tar.exe" -xf "%DIR%\qa.tar" -C "%DIR%" || exit /b 1
del "%DIR%\qa.tar"
if not exist "%DIR%\node_modules" mklink /J "%DIR%\node_modules" "%REPO%\node_modules" >nul
echo ==== %DATE% %TIME% >> "%DIR%\recorrido.log"
node "%DIR%\qa\recorrido-bugs-movil.mjs" publicada recorrido-bugs-movil.json >> "%DIR%\recorrido.log" 2>&1
echo salida=%ERRORLEVEL% >> "%DIR%\recorrido.log"
