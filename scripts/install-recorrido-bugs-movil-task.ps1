# Registra la tarea de Windows que ejecuta cada dia el recorrido de interaccion movil contra la web publicada
# (qa/recorrido-bugs-movil.mjs: Pixel 7 e iPhone 13). Sale con codigo 1 si hay hallazgos.
# 23/12: el lanzador (scripts/recorrido-bugs-movil.cmd) se copia a %LOCALAPPDATA%\web-escritor-recorrido y en cada
# arranque saca qa/ de origin/main: el checkout principal puede estar atrasado semanas. Se lanza oculto con
# ventana-oculta\oculto.vbs (cmd.exe directo abria una consola). Informe y log quedan en esa carpeta.
#   powershell -File scripts/install-recorrido-bugs-movil-task.ps1 [-RepoDir C:\GIT\web-escritor]
param([string]$RepoDir = 'C:\GIT\web-escritor')
$ErrorActionPreference = 'Stop'
$taskName = 'WEB_Recorrido_Bugs_Movil'
$dir = Join-Path $env:LOCALAPPDATA 'web-escritor-recorrido'
$oculto = Join-Path $env:LOCALAPPDATA 'ventana-oculta\oculto.vbs'
if (-not (Test-Path $oculto)) { throw "Falta $oculto (lanzador oculto comun de las tareas)" }
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$lanzador = Join-Path $dir 'recorrido.cmd'
Copy-Item (Join-Path $PSScriptRoot 'recorrido-bugs-movil.cmd') $lanzador -Force
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B //NoLogo `"$oculto`" `"$lanzador`""
$trigger = New-ScheduledTaskTrigger -Daily -At '07:20'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 45)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Recorrido movil real (Playwright) de /recomendaciones/. Ver qa/recorrido-bugs-movil.mjs' | Out-Null
Write-Output "Tarea $taskName registrada (07:20 diaria). Log: $(Join-Path $dir 'recorrido.log')"
