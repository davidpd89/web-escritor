# Registra la tarea de Windows web-escritor-resenas DESACTIVADA (decisión de David, 23/12/2026: el jefe la activa
# tras leer los textos de la prueba). Cada noche: escanea opiniones con el Edge 9295, las transforma con ChatGPT y
# publica por PR de datos (scripts/resenas_lectores.py bucle).
# Corre en un worktree propio que se pone en origin/main antes de cada pasada; si no existe, la primera pasada lo crea.
#   powershell -File scripts/install-resenas-lectores-task.ps1            # registrar (desactivada)
#   Enable-ScheduledTask -TaskName web-escritor-resenas                    # activar (lo hace el jefe)
param(
    [string]$Arbol = 'C:\GIT\wt-resenas-bucle',
    [int]$Libros = 10,
    [int]$GptPuerto = 9263,
    [string]$Hora = '02:30'
)
$ErrorActionPreference = 'Stop'
$taskName = 'web-escritor-resenas'
if ($GptPuerto -in 9240, 9261) { throw "El Edge $GptPuerto es de libros o fichas" }
$repo = (git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir) | Split-Path -Parent
$oculta = Join-Path $env:LOCALAPPDATA 'web-escritor\resenas'
New-Item -ItemType Directory -Path $oculta -Force | Out-Null
$python = (Get-Command python -ErrorAction Stop).Source
$gh = Split-Path (Get-Command gh -ErrorAction Stop).Source
$lanzador = Join-Path $oculta 'resenas-bucle.cmd'
$log = Join-Path $oculta 'bucle.log'
@"
@echo off
rem Generado por scripts/install-resenas-lectores-task.ps1 (web-escritor). Tarea $taskName.
set "PATH=$gh;%PATH%"
set GPT_PUERTO=$GptPuerto
set PYTHONIOENCODING=utf-8
git -C "$repo" fetch -q origin main
if not exist "$Arbol\.git" git -C "$repo" worktree add --detach "$Arbol" origin/main
git -C "$Arbol" checkout -q --detach origin/main
"$python" -u "$Arbol\scripts\resenas_lectores.py" bucle --n $Libros >> "$log" 2>&1
"@ | Set-Content -LiteralPath $lanzador -Encoding ascii
# El registro lo abre el .cmd: con más de dos comillas, `cmd /c` quita la primera y la última y la orden queda rota
# (24/12: la tarea salía con 1 sin ejecutar nada ni dejar registro).
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$lanzador`""
$trigger = New-ScheduledTaskTrigger -Daily -At $Hora
$settings = New-ScheduledTaskSettingsSet -Priority 5 -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) -Disable
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Reseñas de lectores: escaneo (Edge 9295) -> ChatGPT -> PR de datos. Ver scripts/resenas_lectores.py' | Out-Null
Write-Output "Tarea $taskName registrada DESACTIVADA ($Hora, $Libros libros por pasada, GPT $GptPuerto). Log: $log"
