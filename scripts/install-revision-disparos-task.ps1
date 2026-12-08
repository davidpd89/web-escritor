# Registra la tarea de Windows que pide la revisión de Codex y CodeRabbit en las PR de revisión diaria con el gh de
# David: las órdenes de la App las ignoran los dos (scripts/revision_disparos.py).
# Copia los scripts a una carpeta estable para que borrar ramas o worktrees no la rompa.
$ErrorActionPreference = 'Stop'
$taskName = 'WEB_Revision_Disparos'
$dest = Join-Path $env:LOCALAPPDATA 'web-escritor\revision-disparos\scripts'
New-Item -ItemType Directory -Path $dest -Force | Out-Null
foreach ($f in 'revision_disparos.py', 'gh_listas.py') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) -Destination $dest -Force
}
$python = (Get-Command python -ErrorAction Stop).Source
$gh = Split-Path (Get-Command gh -ErrorAction Stop).Source
$script = Join-Path $dest 'revision_disparos.py'
$log = Join-Path (Split-Path $dest) 'disparos.log'
$cmd = "/c set `"PATH=$gh;%PATH%`" && `"$python`" `"$script`" --publicar >> `"$log`" 2>&1"
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument $cmd
# 06:10, después de revision-existente.yml (05:40); la segunda pasada recoge un paquete abierto tarde o a mano.
$triggers = @((New-ScheduledTaskTrigger -Daily -At '06:10'), (New-ScheduledTaskTrigger -Daily -At '12:10'))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Force `
    -Description 'Pide @codex review y @coderabbitai full review en las PR revision/*. Ver scripts/revision_disparos.py' | Out-Null
Write-Output "Tarea $taskName registrada (06:10 y 12:10, recupera si el equipo estaba apagado). Log: $log"
