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
import threading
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


def _comunicar(p: subprocess.Popen, data, plazo: float | None) -> tuple[bool, tuple]:
    """`p.communicate(data)` con plazo y sin `time.sleep`. Devuelve (a_tiempo, (out, err)).

    `communicate(timeout=)` acaba en `Popen.wait(timeout=)`, que en POSIX sondea con `time.sleep` (0,0005 s a 0,05 s):
    un test que parchea `time.sleep` contaba cientos de llamadas de más y el que esperaba una sola fallaba (#2671,
    #2679). Aquí se espera en un hilo con `join(plazo)`, que usa un cerrojo. Al vencer: mata el árbol y espera 30 s a
    que se cierre la tubería; si un nieto fuera del árbol la sigue teniendo, se abandona."""
    if plazo is None:
        return True, p.communicate(data)
    caja: dict = {}

    def _leer() -> None:
        try:
            caja['v'] = p.communicate(data)
        except BaseException as exc:  # noqa: BLE001  # se relanza en el hilo principal
            caja['e'] = exc

    hilo = threading.Thread(target=_leer, name='proceso-comunicar', daemon=True)
    hilo.start()
    hilo.join(plazo)
    a_tiempo = not hilo.is_alive()
    if not a_tiempo:
        matar_arbol(p.pid)
        hilo.join(30)
    if a_tiempo and 'e' in caja:
        raise caja['e']
    return a_tiempo, caja.get('v') or (None, None)


def run(cmd, timeout: float | None = None, check: bool = False, capture_output: bool = False,
        **kw) -> subprocess.CompletedProcess:
    """`subprocess.run` que, al vencer `timeout`, mata el árbol entero y no solo el hijo directo.

    En Windows `git` es un lanzador (Git\\cmd\\git.exe) que arranca mingw64\\bin\\git.exe: `subprocess.run(timeout=)`
    mataba el lanzador y el `git fetch` real seguía vivo, huérfano, con la red y los cierres del repo compartido. El
    22/12/2026 había diez de los carriles de textos, colgados desde las 05:46, y el disco del equipo al 1400 %."""
    data = kw.pop('input', None)
    if data is not None:
        kw['stdin'] = subprocess.PIPE
    if capture_output:
        kw['stdout'] = kw['stderr'] = subprocess.PIPE
    with subprocess.Popen(cmd, start_new_session=os.name != 'nt', **kw) as p:  # noqa: S603  # nosec B603
        a_tiempo, (out, err) = _comunicar(p, data, timeout)
        if not a_tiempo:
            raise subprocess.TimeoutExpired(cmd, timeout, output=out, stderr=err)
    done = subprocess.CompletedProcess(cmd, p.returncode, out, err)
    if check:
        done.check_returncode()
    return done


PLAZO_RED = 600  # un fetch/ls-remote/push sano tarda segundos; 10 min ya es un cuelgue


PAUSA_RED = 20    # entre intentos: lo que tarda en soltarse un cierre del repo compartido


def red(cmd, timeout: float = PLAZO_RED, check: bool = False, intentos: int = 1,
        **kw) -> subprocess.CompletedProcess:
    """Orden git que habla con GitHub (fetch, ls-remote, push, clone): siempre con plazo y, al vencer, cae el árbol.

    Al vencer no lanza: devuelve returncode VENCIDO, que el llamador trata como cualquier fallo de red (check=False)
    o que se convierte en CalledProcessError (check=True). tests/test_git_red_con_plazo.py exige pasar por aquí.

    `intentos` > 1 repite la orden tras un fallo: solo para las que se pueden repetir sin efecto (fetch, ls-remote)."""
    for intento in range(1, intentos + 1):
        try:
            done = run(cmd, timeout=timeout, **kw)
        except subprocess.TimeoutExpired as exc:
            done = subprocess.CompletedProcess(cmd, VENCIDO, exc.output, exc.stderr)
        if done.returncode == 0 or intento == intentos:
            break
        print(f'{orden_git(cmd)}: código {done.returncode} en el intento {intento} de {intentos}; se repite', flush=True)
        threading.Event().wait(PAUSA_RED)
    if check:
        done.check_returncode()
    return done


RED_GIT = frozenset({'fetch', 'push', 'pull', 'ls-remote', 'clone'})
_OPCIONES_CON_VALOR = frozenset({'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--exec-path'})


def orden_git(cmd) -> str:
    """La suborden de `['git', <opciones globales>, <orden>, ...]`: `git -C dir fetch` -> 'fetch'."""
    partes = [str(p) for p in cmd[1:]]
    i = 0
    while i < len(partes):
        if partes[i] in _OPCIONES_CON_VALOR:
            i += 2
        elif partes[i].startswith('-'):
            i += 1
        else:
            return partes[i]
    return ''


def git(cmd, timeout: float | None = None, **kw) -> subprocess.CompletedProcess:
    """Envoltorio único de git (24/12/2026): las órdenes de red (fetch, push, pull, ls-remote, clone) van por red()
    con su plazo (`timeout` o PLAZO_RED); las locales por run(), con `timeout` si se da. Mismo contrato que
    subprocess.run (check, capture_output, input, cwd, env…). Al vencer una de red, con check=True sale
    CalledProcessError (código VENCIDO), como cualquier fallo de red.

    El 24/12 la publicación de textos estuvo 77 min parada en un `git('fetch', ...)` de un envoltorio
    `def git(*args): subprocess.run(['git', *args])`: tests/test_git_red_con_plazo.py exige estos envoltorios aquí."""
    if orden_git(cmd) in RED_GIT:
        return red(cmd, timeout=PLAZO_RED if timeout is None else timeout, **kw)
    return run(cmd, timeout=timeout, **kw)


def arbol_en_main(raiz) -> bool:
    """Pone en origin/main el árbol de un bucle local antes de que publique; False si no lo toca.

    Los lanzadores de Amazon y de textos solo lo hacen al arrancar, una vez al día. El 26/12 el arreglo de la lengua
    (#3198) ya estaba escrito y la publicación siguiente habría vuelto a retirar 17 libros con el código de la mañana.
    Solo toca un árbol enlazado, sin rama y sin cambios: ni el checkout principal, ni la CI, ni trabajo a medias.
    Un fallo de git no impide publicar: sale con el código que haya."""
    raiz = Path(raiz)

    def lee(*args):
        return git(['git', *args], timeout=120, cwd=raiz, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
    try:
        if not (raiz / '.git').is_file() or lee('branch', '--show-current'):
            return False
        if lee('status', '--porcelain', '--untracked-files=no'):
            print('Árbol con cambios: la publicación sale con el código que tiene', flush=True)
            return False
        red(['git', 'fetch', '-q', 'origin', 'main'], timeout=PLAZO_RED, cwd=raiz, check=True)
        git(['git', 'checkout', '-q', '--detach', 'origin/main'], timeout=600, cwd=raiz, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f'Código sin poner al día ({type(exc).__name__}): la publicación sale con el que hay', flush=True)
        return False
    return True


def ejecutar(cmd, plazo: float, salida=None, **kw) -> tuple[int, str]:
    """Ejecuta `cmd` con plazo. Devuelve (rc, texto).

    salida=None captura stdout+stderr y los devuelve en texto; con un fichero abierto escribe allí (texto vacío salvo
    el aviso de plazo vencido). Al vencer: mata el árbol, espera 30 s a que se cierre la tubería y devuelve VENCIDO.
    """
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE if salida is None else salida, stderr=subprocess.STDOUT,  # noqa: S603  # nosec B603
                         stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
                         start_new_session=os.name != 'nt', **kw)
    a_tiempo, (texto, _) = _comunicar(p, None, plazo)
    if a_tiempo:
        return p.returncode, texto or ''
    return VENCIDO, f'sin terminar en {plazo:g} s\n{texto or ""}'
