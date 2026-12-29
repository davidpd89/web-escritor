# Registra la tarea de Windows que abre el siguiente almacén de portadas antes de que el activo se llene.
# Una App de GitHub no puede crear repositorios en una cuenta personal y GITHUB_TOKEN tampoco: lo hace el gh del
# dueño, cada 2 horas (scripts/almacen_portadas.py auto; no toca nada por debajo de 700 MB).
# 29/12: miraba una vez al día; el almacén 4 pasó de 563 MB a 1.032 MB entre dos pasadas y las cargas se quedaron
# sin sitio. Una carga dura unas 3 horas: mirando cada 2, siempre hay una pasada entre dos cargas.
# Los scripts viven en una carpeta estable (borrar ramas o worktrees no la rompe) y ejecutar.cmd la rehace entera
# desde origin/main antes de cada pasada. 25/12: copiaba solo almacen_portadas.py y reading_cover_store.py; cuando este
# empezó a importar ci.proceso, la tarea murió con «No module named 'ci'». Una lista fija de ficheros se queda corta
# con cada import nuevo, así que va la carpeta scripts/ entera (git archive, ~6 MB).
$ErrorActionPreference = 'Stop'
$taskName = 'WEB_Libros_Almacen_Portadas'
$base = Join-Path $env:LOCALAPPDATA 'web-escritor\almacen-portadas'
New-Item -ItemType Directory -Path $base -Force | Out-Null
# El .git común (no el worktree desde el que se instala, que puede borrarse).
$repo = (& git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir).Trim()
$python = (Get-Command python -ErrorAction Stop).Source
$gh = Split-Path (Get-Command gh -ErrorAction Stop).Source
$git = Split-Path (Get-Command git -ErrorAction Stop).Source
$ssh = Split-Path (Get-Command ssh-keygen -ErrorAction Stop).Source
$ejecutar = Join-Path $base 'ejecutar.cmd'
$log = Join-Path $base 'almacen.log'
$lineas = @(
    '@echo off',
    'rem Generado por scripts/install-covers-store-task.ps1: rehace scripts\ desde origin/main y lanza almacen_portadas.py auto.',
    'rem Si git falla, sigue con la copia anterior.',
    "set `"PATH=$gh;$git;$ssh;%PATH%`"",
    'set "B=%~dp0"',
    "git --git-dir=`"$repo`" fetch -q origin main",
    "git --git-dir=`"$repo`" archive --format=tar -o `"%B%scripts.tar`" origin/main scripts && `"%SystemRoot%\System32\tar.exe`" -xf `"%B%scripts.tar`" -C `"%B%.`"",
    'del /q "%B%scripts.tar" 2>nul',
    "`"$python`" `"%B%scripts\almacen_portadas.py`" auto"
)
Set-Content -LiteralPath $ejecutar -Value $lineas -Encoding ASCII
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"`"$ejecutar`" >> `"$log`" 2>&1`""
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 2)
$settings = New-ScheduledTaskSettingsSet -Priority 5 -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Abre el siguiente almacén de portadas si el activo pasa de 700 MB. Ver scripts/almacen_portadas.py' | Out-Null
Write-Output "Tarea $taskName registrada (cada 2 horas, recupera si el equipo estaba apagado). Log: $log"
