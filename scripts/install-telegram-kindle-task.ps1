# Registra la tarea de Windows que elige cada tarde los libros Kindle gratis y rebajados y lanza su envío
# (scripts/telegram_kindle.py). Va en el PC porque Amazon no responde a GitHub Actions.
# El envoltorio copia scripts/ y config/ de origin/main en cada pasada, así que un arreglo fusionado llega solo. La copia
# vive dentro del repositorio (.local, ignorado) para que Node encuentre node_modules/cheerio.
# 17:30, fuera de las horas del envío diario (11:30); 18:45 solo actúa si la primera pasada falló.
$ErrorActionPreference = 'Stop'
$taskName = 'WEB_Libros_Telegram_Kindle'
$repo = (Split-Path (& git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir)).Replace('/', '\')
$oculto = Join-Path $env:LOCALAPPDATA 'ventana-oculta'
$logDir = Join-Path $env:LOCALAPPDATA 'web-escritor\telegram-kindle'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$python = (Get-Command python -ErrorAction Stop).Source
$gh = Split-Path (Get-Command gh -ErrorAction Stop).Source
$cmd = Join-Path $oculto 'telegram-kindle.cmd'
@"
@echo off
rem Generado por scripts/install-telegram-kindle-task.ps1 (web-escritor). Tarea $taskName.
set "PATH=$gh;%PATH%"
set PYTHONIOENCODING=utf-8
set "REPO=$repo"
set "DIR=%REPO%\.local\telegram-kindle"
set "LOG=$logDir\kindle.log"
if not exist "%DIR%" mkdir "%DIR%"
git -C "%REPO%" fetch -q origin main >> "%LOG%" 2>&1
git -C "%REPO%" archive --format=tar -o "%DIR%\codigo.tar" refs/remotes/origin/main scripts config >> "%LOG%" 2>&1 || exit /b 1
tar -xf "%DIR%\codigo.tar" -C "%DIR%" >> "%LOG%" 2>&1 || exit /b 1
"$python" -u "%DIR%\scripts\telegram_kindle.py" >> "%LOG%" 2>&1
"@ | Set-Content -LiteralPath $cmd -Encoding Ascii
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B //NoLogo `"$oculto\oculto.vbs`" `"$cmd`""
$triggers = @((New-ScheduledTaskTrigger -Daily -At '17:30'), (New-ScheduledTaskTrigger -Daily -At '18:45'))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -Priority 5
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Force `
    -Description 'Elige 3 libros Kindle gratis y 2 rebajados y lanza su envío a Telegram y Discord. Ver scripts/telegram_kindle.py' | Out-Null
Write-Output "Tarea $taskName registrada (17:30 y 18:45). Log: $logDir\kindle.log"
