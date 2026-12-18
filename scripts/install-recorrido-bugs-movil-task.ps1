# Registra la tarea de Windows que ejecuta cada dia el recorrido de interaccion movil contra la web publicada
# (qa/recorrido-bugs-movil.mjs: Pixel 7 e iPhone 13). Sale con codigo 1 si hay hallazgos; el informe JSON queda en
# qa-artifacts/ del repo y el resumen en el log. Uso (tras fusionar la PR y con el checkout principal al dia):
#   powershell -File scripts/install-recorrido-bugs-movil-task.ps1 [-RepoDir C:\GIT\web-escritor]
param([string]$RepoDir = 'C:\GIT\web-escritor')
$ErrorActionPreference = 'Stop'
$taskName = 'WEB_Recorrido_Bugs_Movil'
$node = (Get-Command node -ErrorAction Stop).Source
$log = Join-Path $env:LOCALAPPDATA 'web-escritor\recorrido-bugs-movil.log'
New-Item -ItemType Directory -Path (Split-Path $log) -Force | Out-Null
$cmd = "/c cd /d `"$RepoDir`" && `"$node`" qa/recorrido-bugs-movil.mjs publicada recorrido-bugs-movil.json >> `"$log`" 2>&1"
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument $cmd
$trigger = New-ScheduledTaskTrigger -Daily -At '07:20'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description 'Recorrido movil real (Playwright) de /recomendaciones/. Ver qa/recorrido-bugs-movil.mjs' | Out-Null
Write-Output "Tarea $taskName registrada (07:20 diaria). Log: $log"
