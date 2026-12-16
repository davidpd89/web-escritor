#!/usr/bin/env python3
"""Servidor local de QA que SIEMPRE se para: contexto, orden `correr` o estado/parada del puerto.

Por qué (15-16/12/2026, 6 informes de trabajadores): arrancaban `qa_static_server.py 4173` a mano, el comando de QA
fallaba o el turno acababa, y nadie sabía si 4173 seguía ocupado (en Windows no hay `pgrep`), así que la siguiente
QA chocaba con el servidor de la anterior o medía el árbol de otro worktree. Aquí el servidor vive solo mientras dura
el bloque: se arranca sobre ESTE worktree, se espera a que responda y se mata el árbol de procesos entero al salir,
también si el bloque lanza una excepción o se interrumpe.

    python qa/servidor_local.py correr -- node qa/catalogue-device-matrix.mjs   # arranca, exporta QA_ORIGIN, para
    python qa/servidor_local.py estado [--puerto 4173]     # 0 = ocupado (dice quién), 1 = libre
    python qa/servidor_local.py parar  [--puerto 4173]     # para el que arrancó esta herramienta

    from servidor_local import servidor_local
    with servidor_local() as origen: ...                    # origen = 'http://127.0.0.1:4173'

Sin rutas por la línea de órdenes: el servidor sirve siempre la raíz de este repo (Sonar S8707) y el único dato que
llega de fuera es un número de puerto.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PUERTO = 4173
PROHIBIDOS = {9224, 9240, 9261, 9263, 9265}   # navegadores de David y de ChatGPT (norma-corta): nunca se tocan
SIN_VENTANA = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}


class ServidorOcupado(RuntimeError):
    pass


def puerto_valido(valor) -> int:
    n = int(valor)
    if not 1024 <= n <= 65535 or n in PROHIBIDOS:
        raise ValueError(f'puerto no permitido: {n}')
    return n


def escucha(puerto: int, host: str = '127.0.0.1') -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, puerto)) == 0


def _marca(puerto: int) -> Path:
    return RAIZ / '.local' / f'servidor_local-{puerto}.pid'


def _vivo(pid: int) -> bool:
    if os.name == 'nt':
        r = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, check=False,
                           **SIN_VENTANA)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def matar_arbol(pid: int) -> None:
    """Mata el proceso y sus hijos. En Windows `terminate` deja huérfanos a los hijos: taskkill /T.

    El pid también sale del fichero de marca: solo pasa un entero positivo de hasta 10 dígitos (Sonar S6350)."""
    valido = re.fullmatch(r'[1-9]\d{0,9}', str(pid))
    if not valido:
        raise ValueError(f'pid no válido: {pid!r}')
    texto = valido.group()
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', texto, '/T', '/F'], capture_output=True, check=False, **SIN_VENTANA)
        return
    with contextlib.suppress(OSError):
        os.killpg(os.getpgid(int(texto)), signal.SIGKILL)


def _ordenes(puerto: int) -> list[str]:
    return [sys.executable, str(RAIZ / 'scripts' / 'qa_static_server.py'), str(puerto), '--bind', '127.0.0.1',
            '--directory', str(RAIZ)]


@contextlib.contextmanager
def servidor_local(puerto: int = PUERTO, espera: float = 30.0):
    """Sirve este worktree en 127.0.0.1:<puerto> y lo para al salir. Falla si el puerto ya está ocupado."""
    puerto = puerto_valido(puerto)
    if escucha(puerto):
        raise ServidorOcupado(f'el puerto {puerto} ya está ocupado: `python qa/servidor_local.py estado --puerto {puerto}`')
    marca = _marca(puerto)
    marca.parent.mkdir(exist_ok=True)
    proceso = subprocess.Popen(_ordenes(puerto), cwd=RAIZ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=(os.name != 'nt'), **SIN_VENTANA)
    try:
        marca.write_text(str(proceso.pid), encoding='utf-8')
        limite = time.monotonic() + espera
        while not escucha(puerto):
            if proceso.poll() is not None:
                raise RuntimeError(f'el servidor salió con código {proceso.returncode} antes de escuchar')
            if time.monotonic() > limite:
                raise TimeoutError(f'el servidor no escuchó en {espera:.0f} s')
            time.sleep(0.1)
        yield f'http://127.0.0.1:{puerto}'
    finally:
        matar_arbol(proceso.pid)
        with contextlib.suppress(Exception):
            proceso.wait(timeout=10)
        marca.unlink(missing_ok=True)


def estado(puerto: int) -> int:
    ocupado = escucha(puerto)
    marca = _marca(puerto)
    pid = int(marca.read_text(encoding='utf-8')) if marca.is_file() and marca.read_text(encoding='utf-8').isdigit() else None
    if ocupado:
        quien = f'lo arrancó esta herramienta (pid {pid})' if pid and _vivo(pid) else 'dueño desconocido: no es de esta herramienta'
        print(f'{puerto}: OCUPADO, {quien}')
        return 0
    if pid:
        marca.unlink(missing_ok=True)
    print(f'{puerto}: libre')
    return 1


def parar(puerto: int) -> int:
    marca = _marca(puerto)
    if not (marca.is_file() and marca.read_text(encoding='utf-8').isdigit()):
        print(f'{puerto}: no hay servidor de esta herramienta' + (' (pero el puerto está ocupado: no es mío)' if escucha(puerto) else ''))
        return 0 if not escucha(puerto) else 1
    matar_arbol(int(marca.read_text(encoding='utf-8')))
    marca.unlink(missing_ok=True)
    time.sleep(0.3)
    print(f'{puerto}: parado' if not escucha(puerto) else f'{puerto}: SIGUE ocupado')
    return 0 if not escucha(puerto) else 1


def correr(puerto: int, orden: list[str]) -> int:
    if orden and orden[0] == '--':
        orden = orden[1:]
    if not orden:
        print('falta la orden a ejecutar tras --', file=sys.stderr)
        return 2
    try:
        with servidor_local(puerto) as origen:
            env = {**os.environ, 'QA_ORIGIN': origen}
            return subprocess.run(orden, cwd=RAIZ, env=env, check=False).returncode
    except ServidorOcupado as e:
        print(e, file=sys.stderr)
        return 3


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    sub = ap.add_subparsers(dest='orden', required=True)
    for nombre in ('correr', 'estado', 'parar'):
        s = sub.add_parser(nombre)
        s.add_argument('--puerto', type=puerto_valido, default=PUERTO)
    sub.choices['correr'].add_argument('comando', nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    return {'correr': lambda: correr(a.puerto, getattr(a, 'comando', [])), 'estado': lambda: estado(a.puerto),
            'parar': lambda: parar(a.puerto)}[a.orden]()


if __name__ == '__main__':
    sys.exit(main())
