# Registra la tarea de Windows que recoge las visitas (GoatCounter), el rastreo de bots (Cloudflare),
# la busqueda en Bing (API) y las citas de Copilot (bing_web.py, con el Edge 9221) de cada semana.
# Va en este equipo porque sus credenciales viven en .env.local y en la sesion de wrangler, no en GitHub. Cada pasada
# rellena solo las semanas que falten, asi que un equipo apagado unos dias no pierde datos (Cloudflare guarda 31 dias).
# Los scripts se rehacen desde origin/main en cada pasada, como en install-covers-store-task.ps1.
# Al final deja a la cola de trabajadores (~/ia/cola) como mucho un encargo de visibilidad_encargos.py.
# Quitarla: Unregister-ScheduledTask WEB_Visibilidad
$ErrorActionPreference = 'Stop'
$taskName = 'WEB_Visibilidad'
$base = Join-Path $env:LOCALAPPDATA 'web-escritor\visibilidad'
New-Item -ItemType Directory -Path $base -Force | Out-Null
# El .git comun (no el worktree desde el que se instala, que puede borrarse).
$repo = (& git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir).Trim()
$raiz = Split-Path $repo
$python = (Get-Command python -ErrorAction Stop).Source
$git = Split-Path (Get-Command git -ErrorAction Stop).Source
$ejecutar = Join-Path $base 'ejecutar.cmd'
$oculto = Join-Path $base 'oculto.vbs'
$log = Join-Path $base 'visibilidad.log'
$lineas = @(
    '@echo off',
    'rem Generado por scripts/install-visibilidad-task.ps1. Si git falla, sigue con la copia anterior.',
    "set `"PATH=$git;%PATH%`"",
    'set "B=%~dp0"',
    "set `"GIT_DIR=$repo`"",
    "set `"AUTOREPAIR_REPO=$raiz`"",
    'set "PYTHONIOENCODING=utf-8"',
    'echo [%date% %time%]',
    'git fetch -q origin main',
    'git archive --format=tar -o "%B%scripts.tar" origin/main scripts && "%SystemRoot%\System32\tar.exe" -xf "%B%scripts.tar" -C "%B%."',
    'del /q "%B%scripts.tar" 2>nul',
    'cd /d "%B%"',
    "`"$python`" `"%B%scripts\visibilidad.py`" recoger --fuentes goatcounter,cloudflare,bing",
    'set "R=%errorlevel%"',
    "`"$python`" `"%B%scripts\bing_web.py`"",
    'if errorlevel 1 set "R=1"',
    "`"$python`" `"%B%scripts\visibilidad_encargos.py`" encolar",
    'if errorlevel 1 set "R=1"',
    'exit /b %R%'
)
Set-Content -LiteralPath $ejecutar -Value $lineas -Encoding ASCII
# wscript con ventana 0: cmd.exe lanzado por la tarea abriria una consola en pantalla.
$orden = "cmd /c `"`"$ejecutar`" >> `"$log`" 2>&1`"".Replace('"', '""')
Set-Content -LiteralPath $oculto -Value "WScript.Quit CreateObject(`"WScript.Shell`").Run(`"$orden`", 0, True)" -Encoding ASCII
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "`"$oculto`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 12)
$settings = New-ScheduledTaskSettingsSet -Priority 5 -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Visitas, rastreo de bots, Bing y citas de Copilot por semana. Ver scripts/visibilidad.py' | Out-Null
Write-Output "Tarea $taskName registrada (cada 12 horas). Log: $log"
