# Paso previo de amazon-edge.cmd (generado por scripts/install-amazon-edge-task.ps1) antes de arrancar el lector.
# 23/12: al matar el lector (reading-amazon-audit.py) quedaban vivos el Edge 9275 y los hijos spawn_main del barrido
# con el handle de bucle.log heredado; el `>> bucle.log` del lanzador fallaba («Device or resource busy») y la tarea
# devolvía 1 sin una sola línea en el log.
# 1) Cierra los restos de la instancia anterior, y solo esos:
#    - el lector anterior apuntado en lector.pids si sigue vivo (reading-amazon-audit.py run), con su árbol;
#    - python spawn_main cuyo parent_pid es un PID del lector apuntado en lector.pids y ya muerto;
#    - msedge con --remote-debugging-port=<Puerto> cuyo padre ya no existe (con su árbol).
#    Un padre «vivo» con un PID reutilizado (creado después que el hijo) cuenta como muerto.
# 2) Si el log sigue bloqueado, elige bucle-<fecha>.log y avisa por ntfy (scripts/pulso.py).
# Escribe en stdout SOLO la ruta del log que debe usar el lanzador; lo demás va al propio log.
param(
    [Parameter(Mandatory = $true)][string]$Log,
    [int]$Puerto = 9275,
    [string]$Pids = '',
    [string]$Python = 'python',
    [switch]$SinAviso,
    [switch]$SinCerrar
)
$ErrorActionPreference = 'Continue'
$notas = New-Object System.Collections.Generic.List[string]
if (-not $Pids) { $Pids = Join-Path (Split-Path -Parent $Log) 'lector.pids' }

function Get-Procesos {
    $tabla = @{}
    foreach ($p in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) { $tabla[[int]$p.ProcessId] = $p }
    return $tabla
}

function Test-PadreMuerto($proc, $tabla) {
    $padre = $tabla[[int]$proc.ParentProcessId]
    if ($null -eq $padre) { return $true }
    return ($padre.CreationDate -and $proc.CreationDate -and $padre.CreationDate -gt $proc.CreationDate)
}

function Stop-Arbol([int]$id, [string]$que) {
    & taskkill.exe /T /F /PID $id 2>&1 | Out-Null
    $notas.Add("limpieza: cerrado $que (PID $id)")
}

if (-not $SinCerrar) {
    $lectores = @()
    if (Test-Path -LiteralPath $Pids) {
        $lectores = @(Get-Content -LiteralPath $Pids -ErrorAction SilentlyContinue | Where-Object { $_ -match '^\s*\d+\s*$' } | ForEach-Object { [int]$_ })
    }
    $tabla = Get-Procesos
    # 23/12: relanzar la tarea con un lector aún vivo dejaba DOS lectores a la vez (mismo Edge 9275 y mismo estado del
    # barrido). Un lector apuntado en lector.pids que sigue vivo y sigue siendo reading-amazon-audit.py run se cierra
    # con su árbol: manda el arranque nuevo, que trae el código recién sacado de origin/main.
    foreach ($id in $lectores) {
        $p = $tabla[[int]$id]
        if ($null -eq $p -or $p.Name -notmatch '^python') { continue }
        if ("$($p.CommandLine)" -notmatch 'reading-amazon-audit\.py"?\s+run(\s|$)') { continue }
        Stop-Arbol ([int]$id) 'lector anterior aun vivo'
    }
    if ($notas.Count) { Start-Sleep -Seconds 2 }
    $tabla = Get-Procesos
    foreach ($p in $tabla.Values) {
        if ($p.Name -notmatch '^python') { continue }
        if ("$($p.CommandLine)" -notmatch 'spawn_main\(parent_pid=(\d+)') { continue }
        if ($lectores -notcontains [int]$Matches[1]) { continue }
        if (Test-PadreMuerto $p $tabla) { Stop-Arbol ([int]$p.ProcessId) "spawn_main huerfano del lector $($Matches[1])" }
    }
    $tabla = Get-Procesos
    $patron = "--remote-debugging-port=$Puerto(\s|`"|$)"
    foreach ($p in $tabla.Values) {
        if ($p.Name -ne 'msedge.exe') { continue }
        if ("$($p.CommandLine)" -notmatch $patron) { continue }
        if (Test-PadreMuerto $p $tabla) { Stop-Arbol ([int]$p.ProcessId) "Edge $Puerto huerfano" }
    }
    if ($notas.Count) { Start-Sleep -Seconds 2 }  # que Windows suelte los handles de los procesos cerrados
}

function Test-Escribible([string]$ruta) {
    try {
        $dir = Split-Path -Parent $ruta
        if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        $fs = [System.IO.File]::Open($ruta, [System.IO.FileMode]::Append, [System.IO.FileAccess]::Write, [System.IO.FileShare]::ReadWrite)
        $fs.Close()
        return $true
    } catch { return $false }
}

$usar = $Log
if (-not (Test-Escribible $Log)) {
    $base = [System.IO.Path]::GetFileNameWithoutExtension($Log)
    $usar = Join-Path (Split-Path -Parent $Log) ("$base-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
    $texto = "$Log sigue bloqueado tras la limpieza; este arranque escribe en $usar. Mira que proceso lo retiene."
    $notas.Add("AVISO: $texto")
    if (-not $SinAviso) {
        $scripts = $PSScriptRoot -replace "'", ''
        $codigo = "import sys; sys.path.insert(0, r'$scripts'); import pulso; pulso.ntfy(sys.argv[1], sys.argv[2])"
        & $Python -c $codigo 'Lector Amazon: log bloqueado' $texto 2>&1 | Out-Null
    }
}
if ($notas.Count) {
    try { Add-Content -LiteralPath $usar -Value $notas -Encoding UTF8 } catch { }
}
Write-Output $usar
