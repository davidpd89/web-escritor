# Registra la tarea de Windows web-escritor-amazon: UN solo Edge (puerto 9275, perfil edge-amazon-lector) y UN solo
# proceso para todo Amazon (23/12, David): reading-amazon-audit.py run --barrido 1. En la pestaña del lector se turnan
# fichas, paginas de autor y novedades de listados; el barrido rapido de categorias (scripts/amazon_barrido.py) va en
# 1 pestana del mismo Edge (2 en total con la del lector). Da de baja las tareas antiguas de un Edge aparte (web-escritor-amazon-listados, 9276, y
# web-escritor-amazon-barrido, 9290).
# El lanzador .cmd (en %LOCALAPPDATA%\ventana-oculta) pone el worktree de ejecucion en origin/main antes de cada
# arranque (nunca una copia fija) y wscript oculto.vbs lo corre sin ventana. Cada arranque dura --hours 23.5; la tarea
# lo relanza cada 30 min si no esta en marcha (MultipleInstances IgnoreNew), asi que vuelve solo tras un fallo o un
# reinicio y coge el codigo nuevo de main en el siguiente arranque. El pulso vigila la tarea y bucle.log.
$ErrorActionPreference = 'Stop'
$taskName = 'web-escritor-amazon'
$antiguas = @('web-escritor-amazon-listados', 'web-escritor-amazon-barrido')
$oculta = Join-Path $env:LOCALAPPDATA 'ventana-oculta'
$vbs = Join-Path $oculta 'oculto.vbs'
if (-not (Test-Path -LiteralPath $vbs)) { throw "Falta $vbs (lanzador sin ventana de las demas tareas)" }
$python = Join-Path $env:LOCALAPPDATA 'Programs\Python311\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = (Get-Command python -ErrorAction Stop).Source }
$lanzador = Join-Path $oculta 'amazon-edge.cmd'
$cmd = @"
@echo off
rem Generado por scripts/install-amazon-edge-task.ps1 (web-escritor). Tarea $taskName.
rem Un solo Edge (9275) para todo Amazon: fichas, autores, novedades y barrido rapido (1 pestana).
set WT=C:\GIT\wt-amazon-edge-lector
set GIT_ASK_YESNO=false
git -C C:\GIT\web-escritor fetch -q origin main
if not exist "%WT%\.git" git -C C:\GIT\web-escritor worktree add --detach "%WT%" origin/main
if not exist "%WT%\.git" exit /b 1
git -C "%WT%" checkout -q -f --detach origin/main
if not exist "%WT%\.local\amazon-edge" mkdir "%WT%\.local\amazon-edge"
rem El estado vive fuera de C:\GIT (se perdio al recrear el worktree el 22/12).
if not exist "%LOCALAPPDATA%\amazon-listados-estado" mkdir "%LOCALAPPDATA%\amazon-listados-estado"
if not exist "%WT%\.local\amazon-listados" mklink /J "%WT%\.local\amazon-listados" "%LOCALAPPDATA%\amazon-listados-estado" >nul
for %%D in (reading-amazon-audit amazon-autores) do (
  if not exist "%LOCALAPPDATA%\amazon-fichas-estado\%%D" mkdir "%LOCALAPPDATA%\amazon-fichas-estado\%%D"
  if not exist "%WT%\.local\%%D" mklink /J "%WT%\.local\%%D" "%LOCALAPPDATA%\amazon-fichas-estado\%%D" >nul
)
rem El barrido escribe en el .local del checkout principal, que lee importar_barrido al publicar.
set BARRIDO_OUT=C:\GIT\web-escritor\.local\amazon-barrido
if not exist "%BARRIDO_OUT%" mkdir "%BARRIDO_OUT%"
set PYTHONIOENCODING=utf-8
set LOG=%WT%\.local\amazon-edge\bucle.log
rem 23/12: restos del lector anterior (Edge 9275 y spawn_main huerfanos) retenian bucle.log y el arranque moria en
rem silencio. amazon-edge-limpiar.ps1 los cierra y, si el log sigue bloqueado, devuelve bucle-<fecha>.log y avisa.
for /f "delims=" %%L in ('powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%WT%\scripts\amazon-edge-limpiar.ps1" -Log "%LOG%" -Puerto 9275 -Python "$python"') do set "LOG=%%L"
set RESPALDO=%WT%\.local\amazon-edge\bucle-respaldo-%RANDOM%.log
(echo --- %DATE% %TIME% arranque>> "%LOG%") 2>nul || set "LOG=%RESPALDO%"
if "%LOG%"=="%RESPALDO%" echo --- %DATE% %TIME% arranque: el log elegido seguia bloqueado, uso este>> "%LOG%"
cd /d "%WT%"
"$python" -u scripts\reading-amazon-audit.py run --hours 23.5 --barrido 1 >> "%LOG%" 2>&1
"@
Set-Content -LiteralPath $lanzador -Value $cmd -Encoding ASCII
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B //NoLogo `"$vbs`" `"$lanzador`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -Priority 5 -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Un solo Edge (9275) para todo Amazon: fichas, autores, novedades y barrido. Ver scripts/install-amazon-edge-task.ps1' | Out-Null
foreach ($vieja in $antiguas) {
    if (Get-ScheduledTask -TaskName $vieja -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $vieja -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $vieja -Confirm:$false
        Write-Output "Tarea antigua $vieja dada de baja (su Edge se cierra aparte: puertos 9276 y 9290)."
    }
}
Write-Output "Tarea $taskName registrada (cada 30 min si no esta en marcha). Lanzador: $lanzador. Log: C:\GIT\wt-amazon-edge-lector\.local\amazon-edge\bucle.log"
