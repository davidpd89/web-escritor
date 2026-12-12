"""RAM de trabajadores Windows. Informe por defecto; --aplicar cierra solo huérfanos inequívocos.

No basta con CPU baja: Claude debe usar stdio sin padre y pertenecer a un perfil
trabajador explícito (--perfil-trabajador RUTA). Python solo admite servir.py
en ese perfil, sin padre ni listeners. Edge se mide pero se conserva: su lanzador
puede terminar normalmente. No registra tareas ni modifica perfiles.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import time

PROTEGIDOS = ('9224', '9227', '9240', '9261', '9262', '9263', '9265')
PROCESOS = r"""
$ErrorActionPreference='Stop'
$net=@(Get-NetTCPConnection -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess)
$net+=@(Get-NetUDPEndpoint -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess)
@(Get-CimInstance Win32_Process | ForEach-Object {
 [pscustomobject]@{pid=$_.ProcessId; parent=$_.ParentProcessId; name=$_.Name;
 created=$_.CreationDate.ToUniversalTime().ToString('o'); command=$_.CommandLine;
 ram=$_.WorkingSetSize; cpu=([double]$_.KernelModeTime+[double]$_.UserModeTime)/10000000;
 network=($_.ProcessId -in $net)}
}) | ConvertTo-Json -Compress
"""


def normal(s):
    return (s or '').lower().replace('\\', '/')


def fecha(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def identidad(p):
    return p['pid'], p['created'], p['command']


def perfil_propio(cmd, nombre, perfiles):
    # --add-dir solo concede acceso: no identifica al dueño de la sesión.
    for perfil in perfiles:
        ruta = re.escape(perfil + '/') + r'[^"\s]+'
        if nombre == 'claude.exe' and (re.match(r'^"?' + ruta + r'"?(?:\s|$)', cmd)
                                      or re.search(r'--settings(?:=|\s+)"?' + ruta + r'"?(?:\s|$)', cmd)):
            return True
        if nombre in ('python.exe', 'pythonw.exe') and re.search(
                r'(?:^|\s)"?' + re.escape(perfil + '/') + r'[^"\s]*servir\.py"?(?:\s|$)', cmd):
            return True
    return False


def recoger():
    r = subprocess.run(['powershell', '-NoProfile', '-Command', PROCESOS],
                       capture_output=True, text=True, check=True, timeout=60)
    return json.loads(r.stdout)


def motivo(p, procesos, anterior, perfiles, ahora):
    """Vacío = elegible. Ante información incompleta se conserva."""
    cmd = normal(p.get('command'))
    nombre = p['name'].lower()
    if not cmd or not perfil_propio(cmd, nombre, perfiles):
        return 'sin perfil trabajador explícito'
    if any(puerto in cmd for puerto in PROTEGIDOS) or any(
            x in cmd for x in ('bucle', 'reading-text', 'reading-author', 'remote-control', '--sdk-url')):
        return 'servicio protegido'
    if nombre == 'claude.exe':
        if '--input-format stream-json' not in cmd or '--permission-prompt-tool=stdio' not in cmd:
            return 'Claude sin contrato stdio de VS Code'
    elif nombre in ('python.exe', 'pythonw.exe'):
        if not re.search(r'(?:^|[/\s"\x27])servir\.py(?:[\s"\x27]|$)', cmd):
            return 'Python no es servir.py'
    else:
        return 'proceso conservado (incluye Edge)'
    padre = next((x for x in procesos if x['pid'] == p['parent']), None)
    if padre and fecha(padre['created']) <= fecha(p['created']):
        return 'padre vivo'
    if any(x['parent'] == p['pid'] and fecha(x['created']) >= fecha(p['created']) for x in procesos):
        return 'tiene hijos'
    if p.get('network', True):
        return 'conexión o listener activo'
    if (ahora - fecha(p['created'])).total_seconds() < 3600:
        return 'menos de una hora'
    previo = next((x for x in anterior if identidad(x) == identidad(p)), None)
    if previo is None or p['cpu'] != previo['cpu']:
        return 'nuevo o CPU ha avanzado'
    return ''


def cerrar(p):
    # La instancia CIM se vuelve a identificar por PID, fecha y orden antes de Terminate.
    # No taskkill /T: nunca extender el cierre a descendientes no comprobados.
    payload = json.dumps(p, ensure_ascii=True).encode().hex()
    orden = r"""
$ErrorActionPreference='Stop'
$hex='PAYLOAD'
$bytes=for($i=0;$i -lt $hex.Length;$i+=2){[Convert]::ToByte($hex.Substring($i,2),16)}
$expected=[Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json
$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$expected.pid)
if(!$p -or $p.CreationDate.ToUniversalTime().ToString('o') -ne $expected.created -or $p.CommandLine -cne $expected.command){throw 'Identidad cambió'}
$result=Invoke-CimMethod -InputObject $p -MethodName Terminate
if($result.ReturnValue -ne 0){throw ('Terminate: '+$result.ReturnValue)}
""".replace('PAYLOAD', payload)
    subprocess.run(['powershell', '-NoProfile', '-Command', orden], check=True,
                   capture_output=True, text=True, timeout=30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aplicar', action='store_true')
    parser.add_argument('--perfil-trabajador', action='append', default=[],
                        help='ruta absoluta de configuración exclusiva del trabajador; nunca perfil compartido')
    args = parser.parse_args()
    perfiles = [normal(x).rstrip('/') for x in args.perfil_trabajador]
    # Evitar marcadores genéricos como C:/, Users o el repo compartido.
    if any(not x.startswith('c:/') or len(x.split('/')) < 5 for x in perfiles):
        parser.error('usa una ruta absoluta específica de perfil trabajador')
    antes = recoger()
    time.sleep(10)
    despues = recoger()
    resumen = {}
    candidatos = cerrados = 0
    for p in despues:
        if p['name'].lower() not in ('claude.exe', 'code.exe', 'msedge.exe', 'python.exe', 'pythonw.exe'):
            continue
        fila = resumen.setdefault(p['name'], {'procesos': 0, 'MiB': 0, 'sin_cpu': 0})
        fila['procesos'] += 1
        fila['MiB'] += int(p['ram']) / 1048576
        previo = next((x for x in antes if identidad(x) == identidad(p)), None)
        fila['sin_cpu'] += int(previo is not None and previo['cpu'] == p['cpu'])
        razon = motivo(p, despues, antes, perfiles, dt.datetime.now(dt.timezone.utc))
        if razon:
            continue
        candidatos += 1
        if args.aplicar:
            actuales = recoger()
            actual = next((x for x in actuales if identidad(x) == identidad(p)), None)
            if actual and not motivo(actual, actuales, despues, perfiles, dt.datetime.now(dt.timezone.utc)):
                cerrar(actual)
                cerrados += 1
    for fila in resumen.values():
        fila['MiB'] = round(fila['MiB'])
    print(json.dumps({'resumen': resumen, 'candidatos': candidatos, 'cerrados': cerrados,
                      'modo': 'aplicar' if args.aplicar else 'informe'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
