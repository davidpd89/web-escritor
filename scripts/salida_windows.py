"""Lectura segura de la salida de comandos de Windows (tasklist, wmic, netstat).

Esos comandos escriben con la pagina de codigos de la consola (cp850/cp1252...), no con UTF-8:
text=True revienta con UnicodeDecodeError. Aqui se leen bytes y se decodifican con errors="replace".
"""
import locale
import subprocess


def decodificar(datos: bytes | None, codificacion: str | None = None) -> str:
    if not datos:
        return ''
    enc = codificacion or locale.getpreferredencoding(False) or 'cp1252'
    try:
        return datos.decode(enc, errors='replace')
    except LookupError:
        return datos.decode('cp1252', errors='replace')


def salida_comando(args, **kw) -> str:
    """stdout del comando decodificado con la codificacion de consola; nunca lanza UnicodeDecodeError."""
    kw.pop('text', None)
    kw.pop('errors', None)
    kw.pop('encoding', None)
    r = subprocess.run(args, capture_output=True, **kw)
    return decodificar(r.stdout)


def pid_en_tasklist(pid: int) -> bool:
    return str(pid) in salida_comando(['tasklist', '/FI', f'PID eq {pid}', '/NH'], check=False)
