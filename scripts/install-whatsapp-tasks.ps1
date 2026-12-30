# Registra las dos tareas de Windows de los canales de WhatsApp (scripts/whatsapp_publicar.py). Van en el PC: la sesión
# de WhatsApp Web vive en su Edge. Cada pasada copia scripts/, config/ y data/communities.json de origin/main, así que un
# arreglo fusionado llega solo. La segunda hora de cada tarea solo actúa si la primera dejó algo sin enviar.
$ErrorActionPreference = 'Stop'
$repo = (Split-Path (& git -C $PSScriptRoot rev-parse --path-format=absolute --git-common-dir)).Replace('/', '\')
$oculto = Join-Path $env:LOCALAPPDATA 'ventana-oculta'
$logDir = Join-Path $env:LOCALAPPDATA 'web-escritor\whatsapp'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$python = (Get-Command python -ErrorAction Stop).Source

$tareas = @(
    @{ Nombre = 'WEB_Libros_WhatsApp_Novedades'; Cmd = 'whatsapp-novedades.cmd'; Args = '--enviar --solo todos --solo audiolibros'; Horas = '12:00', '13:30' },
    @{ Nombre = 'WEB_Libros_WhatsApp_Ebooks'; Cmd = 'whatsapp-ebooks.cmd'; Args = '--enviar --solo kindle'; Horas = '18:15', '20:45' }
)
foreach ($t in $tareas) {
    $cmd = Join-Path $oculto $t.Cmd
    @"
@echo off
rem Generado por scripts/install-whatsapp-tasks.ps1 (web-escritor). Tarea $($t.Nombre).
set PYTHONIOENCODING=utf-8
set "REPO=$repo"
set "DIR=%REPO%\.local\whatsapp"
set "LOG=$logDir\whatsapp.log"
if not exist "%DIR%" mkdir "%DIR%"
git -C "%REPO%" fetch -q origin main >> "%LOG%" 2>&1
git -C "%REPO%" archive --format=tar -o "%DIR%\codigo.tar" refs/remotes/origin/main scripts config data/communities.json >> "%LOG%" 2>&1 || exit /b 1
tar -xf "%DIR%\codigo.tar" -C "%DIR%" >> "%LOG%" 2>&1 || exit /b 1
"$python" -u "%DIR%\scripts\whatsapp_publicar.py" $($t.Args) >> "%LOG%" 2>&1
"@ | Set-Content -LiteralPath $cmd -Encoding Ascii
    $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B //NoLogo `"$oculto\oculto.vbs`" `"$cmd`""
    $triggers = @($t.Horas | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -Priority 5
    Register-ScheduledTask -TaskName $t.Nombre -Action $action -Trigger $triggers -Settings $settings -Force `
        -Description 'Publica en los canales de WhatsApp. Ver scripts/whatsapp_publicar.py' | Out-Null
    Write-Output "Tarea $($t.Nombre) registrada ($($t.Horas -join ', ')). Log: $logDir\whatsapp.log"
}
