#!/usr/bin/env python3
"""Supervisor común de procesos de la CI: plazo por proceso y, al vencer, cae el árbol entero (CI-024, 06/12).

`subprocess.run(timeout=)` mata solo al hijo directo: un contrato o un paso colgado dejaba vivos a sus nietos (un
servidor en un puerto, un navegador) y, sin plazo, se comía el job hasta su `timeout-minutes`. Aquí cada proceso va
en su propio grupo (POSIX) o se mata con `taskkill /T` (Windows) al vencer su plazo, y el resultado es el código
VENCIDO (124, como GNU timeout) con lo que llegó a escribir. El plazo del job queda como último cortafuegos.

Lo usan scripts/confirmar_fallos.py (reintento de contratos) y scripts/ci/pasos_paralelo.py (pasos de la QA de
navegador). Los contratos de la puerta (run-python-contracts.sh, run-node-contracts.sh) usan GNU timeout, que también
señala al grupo entero.
"""
from __future__ import annotations

import os
import signal
import subprocess
from pathlib import Path

VENCIDO = 124  # mismo código que GNU timeout


def matar_arbol(pid: int) -> None:
    """El proceso y sus descendientes (servidores, navegadores que lanzó)."""
    if os.name == 'nt':
        taskkill = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe')
        subprocess.run([taskkill, '/T', '/F', '/PID', str(pid)], capture_output=True, check=False)  # noqa: S603  # nosec B603
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass   # el grupo ya terminó


def run(cmd, *, timeout: float, check: bool = False, capture_output: bool = False, **kw):
    """`subprocess.run` con plazo que, al vencer, mata el árbol entero y relanza TimeoutExpired.

    22/12: en Windows `git` es un envoltorio (Git\\cmd\\git.exe) que lanza el git.exe real; `subprocess.run(timeout=)`
    mataba solo el envoltorio y el `git fetch` nieto seguía vivo. Los bucles de textos acumularon 16 fetch huérfanos
    en dos horas, que se pisaban entre sí y hacían vencer los siguientes. Mismo contrato que subprocess.run."""
    if capture_output:
        kw['stdout'] = kw['stderr'] = subprocess.PIPE
    entrada = kw.pop('input', None)
    kw.setdefault('stdin', subprocess.DEVNULL if entrada is None else subprocess.PIPE)
    with subprocess.Popen(cmd, start_new_session=os.name != 'nt', **kw) as p:  # noqa: S603  # nosec B603
        try:
            out, err = p.communicate(entrada, timeout=timeout)
        except subprocess.TimeoutExpired:
            matar_arbol(p.pid)
            try:
                p.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                pass   # un nieto fuera del árbol con la tubería abierta: se abandona
            raise
    r = subprocess.CompletedProcess(cmd, p.returncode, out, err)
    if check:
        r.check_returncode()
    return r


PLAZO_RED = 300   # s para un fetch/ls-remote/push/clone: GitHub contesta en segundos; el colgado no vuelve nunca


def git_red(cmd, *, timeout: float = PLAZO_RED, check: bool = False, **kw):
    """git que habla con GitHub (fetch, ls-remote, push, clone), siempre con plazo.

    22/12: un `git fetch` de catalogo_estado.leer() sin plazo se quedó parado en su rev-list y dejó las fichas de
    autor sin escribir una hora. Al vencer el plazo cae el árbol entero y se devuelve VENCIDO como un fallo de red
    más (con check=True, CalledProcessError), para que el reintento o el aviso que ya tenga quien llama sigan igual."""
    try:
        r = run(cmd, timeout=timeout, **kw)
    except subprocess.TimeoutExpired as exc:
        vacio = '' if kw.get('text') or kw.get('encoding') else b''
        aviso = f'git sin respuesta en {timeout:g} s'
        r = subprocess.CompletedProcess(cmd, VENCIDO, exc.output or vacio, aviso if vacio == '' else aviso.encode())
    if check:
        r.check_returncode()
    return r


def ejecutar(cmd, plazo: float, salida=None, **kw) -> tuple[int, str]:
    """Ejecuta `cmd` con plazo. Devuelve (rc, texto).

    salida=None captura stdout+stderr y los devuelve en texto; con un fichero abierto escribe allí (texto vacío salvo
    el aviso de plazo vencido). Al vencer: mata el árbol, espera 30 s a que se cierre la tubería y devuelve VENCIDO.
    """
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE if salida is None else salida, stderr=subprocess.STDOUT,  # noqa: S603  # nosec B603
                         stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
                         start_new_session=os.name != 'nt', **kw)
    try:
        texto, _ = p.communicate(timeout=plazo)
        return p.returncode, texto or ''
    except subprocess.TimeoutExpired as exc:
        matar_arbol(p.pid)
        try:
            resto, _ = p.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            resto = ''   # un nieto fuera del grupo sigue con la tubería: se abandona, no se espera
        return VENCIDO, f'sin terminar en {plazo:g} s\n{resto or exc.output or ""}'
