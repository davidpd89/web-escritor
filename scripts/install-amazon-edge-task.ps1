# Registra la tarea de Windows web-escritor-amazon-barrido: barrido rapido continuo de Libros (castellano) de amazon.es
# con su propio Edge (puerto 9290, perfil en .local/amazon-barrido/perfiles), scripts/amazon_barrido.py.
# Mismo patron que web-escritor-amazon-listados: el lanzador .cmd (en %LOCALAPPDATA%\ventana-oculta) pone un worktree
# de ejecucion en origin/main antes de cada arranque (nunca una copia fija) y wscript oculto.vbs lo corre sin ventana.
# Cada arranque dura --horas 23.75; la tarea lo relanza cada 30 min si no esta en marcha (MultipleInstances IgnoreNew),
# asi que tambien vuelve solo tras un fallo o un reinicio. El pulso vigila la tarea y el registro barrido.log.
$ErrorActionPreference = 'Stop'
$taskName = 'web-escritor-amazon-barrido'
$oculta = Join-Path $env:LOCALAPPDATA 'ventana-oculta'
$vbs = Join-Path $oculta 'oculto.vbs'
if (-not (Test-Path -LiteralPath $vbs)) { throw "Falta $vbs (lanzador sin ventana de las demas tareas)" }
$python = Join-Path $env:LOCALAPPDATA 'Programs\Python311\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = (Get-Command python -ErrorAction Stop).Source }
$lanzador = Join-Path $oculta 'amazon-barrido.cmd'
$cmd = @"
@echo off
rem Generado por scripts/install-amazon-barrido-task.ps1 (web-escritor). Tarea $taskName.
rem Barrido rapido continuo de amazon.es (Edge 9290). Escribe en el .local del checkout principal, que lee importar_barrido.
set WT=C:\GIT\wt-amazon-barrido
set GIT_ASK_YESNO=false
set OUT=C:\GIT\web-escritor\.local\amazon-barrido
if not exist "%OUT%" mkdir "%OUT%"
set LOG=%OUT%\barrido.log
git -C C:\GIT\web-escritor fetch -q origin main
if not exist "%WT%\.git" git -C C:\GIT\web-escritor worktree add --no-checkout --detach "%WT%" origin/main
if not exist "%WT%\.git" exit /b 1
git -C "%WT%" sparse-checkout set --cone scripts config
git -C "%WT%" checkout -q -f --detach origin/main
if not exist "%WT%\scripts\amazon_barrido.py" (
  echo --- %DATE% %TIME% amazon_barrido.py aun no esta en origin/main >> "%LOG%"
  exit /b 0
)
echo --- %DATE% %TIME% arranque >> "%LOG%"
set BARRIDO_OUT=%OUT%
set PYTHONIOENCODING=utf-8
cd /d "%WT%"
"$python" -u scripts\amazon_listados.py barrer --pestanas 4 --puerto 9290 --horas 23.75 >> "%LOG%" 2>&1
"@
Set-Content -LiteralPath $lanzador -Value $cmd -Encoding ASCII
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B //NoLogo `"$vbs`" `"$lanzador`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 30)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Barrido rapido continuo de Libros (castellano) de amazon.es, Edge 9290. Ver scripts/amazon_barrido.py' | Out-Null
Write-Output "Tarea $taskName registrada (cada 30 min si no esta en marcha). Lanzador: $lanzador. Log: C:\GIT\web-escritor\.local\amazon-barrido\barrido.log"
