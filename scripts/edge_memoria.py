"""Renueva el proceso gráfico de los Edge de trabajo cuando se hincha, sin cerrar el navegador ni sus pestañas.

25/12/2026: el Edge del lector de Amazon llevaba 4 h abierto y su proceso gráfico había crecido a 1,4 GB; con 16 GB en el
equipo, Windows paginaba y las cuatro IA de textos iban al paso del disco. Edge rehace ese proceso solo en segundos, con
las mismas pestañas y la misma sesión. Lo llama cada CADA_S el supervisor de scripts/textos_carril_unico.py.

  python scripts/edge_memoria.py            renueva lo que pase del tope
  python scripts/edge_memoria.py --ver      solo lo dice
"""
import argparse
import json
import os
import re
import subprocess
import sys

PUERTOS = ('9239', '9240', '9264', '9267', '9275')  # los nuestros; el Edge personal y los de otras tareas no se miran
TOPE_MB = 400  # recién abierto ocupa entre 80 y 200
CADA_S = 10 * 60
CONSULTA = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Select-Object ProcessId,ParentProcessId,"
            "@{n='mb';e={[int]($_.PrivatePageCount/1MB)}},CommandLine | ConvertTo-Json -Compress")
SIN_VENTANA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def procesos():
    """Los procesos de Edge: [{ProcessId, ParentProcessId, mb, CommandLine}]."""
    salida = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', CONSULTA], capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=60, creationflags=SIN_VENTANA).stdout
    datos = json.loads(salida or '[]')
    return datos if isinstance(datos, list) else [datos]


def hinchados(lista, puertos=PUERTOS, tope=TOPE_MB):
    """[(puerto, pid, MB)] de los procesos gráficos que pasan del tope y cuelgan de un Edge de `puertos`."""
    puerto = {}
    for p in lista:
        orden = p.get('CommandLine') or ''
        if '--type=' not in orden and (m := re.search(r'--remote-debugging-port=(\d+)', orden)):
            puerto[p['ProcessId']] = m.group(1)
    return [(puerto[p['ParentProcessId']], p['ProcessId'], p['mb']) for p in lista
            if '--type=gpu-process' in (p.get('CommandLine') or '') and p['mb'] > tope and puerto.get(p['ParentProcessId']) in puertos]


def cerrar(pid):
    subprocess.run(['taskkill', '/PID', str(pid), '/F'], capture_output=True, timeout=30, creationflags=SIN_VENTANA)


def renovar(ver=False, avisar=print, listar=procesos, matar=cerrar):
    """Cuántos ha renovado. Un fallo al mirar no para a quien llama: vuelve a intentarlo en la siguiente pasada."""
    if os.name != 'nt' and listar is procesos:
        return 0
    try:
        casos = hinchados(listar())
        for puerto, pid, mb in casos:
            avisar(f'Edge {puerto}: el proceso gráfico ocupa {mb} MB' + ('' if ver else '; se renueva'))
            if not ver:
                matar(pid)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        avisar(f'memoria de Edge sin mirar: {type(exc).__name__}')
        return 0
    return len(casos)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ver', action='store_true')
    renovar(ap.parse_args().ver)
    sys.exit(0)
