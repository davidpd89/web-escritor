#!/usr/bin/env python3
"""Cerrojo entre worktrees para los builds pesados locales (17/12/2026, pedido de David: que no vuelva a pasar).

Problema medido: dos trabajadores generaban el catálogo a la vez (materializar_generados.py --asegurar ->
build-reading-catalogue.py 1,5 GB y build-pagefind-index.py + pagefind 0,9-1,7 GB). La RAM libre bajaba a 0,5-0,9 GB de
15,8 y todos esperaban a todos.

Un fichero de bloqueo común a todos los worktrees del usuario (`%LOCALAPPDATA%\\web-escritor\\build-pesado.lock`, con
pid, worktree y hora) deja pasar a un solo build pesado. El segundo espera y avisa cada 30 s
(«ESPERANDO BUILD PESADO DE <pid>/<worktree>»). El tope de espera se calcula: el doble de lo que tardó el build anterior,
registrado en `duraciones.json` del mismo directorio. Pasado el tope:
  - si llama la puerta local (puerta_previa / antes_de_push, que lo declaran en WEB_ESCRITOR_LLAMANTE): imprime
    «BUILD DELEGADO A ACTIONS: usa regenerar-pr» y sale con 0 (lo cubre Actions);
  - si no, sale con 75 (EX_TEMPFAIL) diciendo quién lo tiene.
El cerrojo es rancio si su pid ya no vive (o si tiene más de TECHO_RANCIO_S: el pid pudo reutilizarse).
En CI (GITHUB_ACTIONS) no se usa. Un proceso hijo del que ya tiene el cerrojo (materializar -> build-*) pasa sin
esperar: el dueño se hereda por WEB_ESCRITOR_CERROJO_DUENO.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
AVISO_S = 30                       # cada cuánto avisa el que espera
DURACION_POR_DEFECTO_S = 600       # sin historial: se supone un build de 10 min -> tope de 20 min
TECHO_RANCIO_S = 3 * 3600          # un cerrojo más viejo que esto es rancio aunque el pid «viva» (pid reutilizado)
PUERTAS = ('puerta_previa', 'antes_de_push')
ENV_LLAMANTE = 'WEB_ESCRITOR_LLAMANTE'
ENV_DUENO = 'WEB_ESCRITOR_CERROJO_DUENO'
ENV_DIR = 'WEB_ESCRITOR_CERROJO_DIR'   # solo para pruebas
SALIDA_OCUPADO = 75


def directorio() -> Path:
    """Ruta común a todos los worktrees del usuario."""
    if os.environ.get(ENV_DIR):
        return Path(os.environ[ENV_DIR])
    base = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return Path(base) / 'web-escritor'


def en_ci() -> bool:
    return bool(os.environ.get('GITHUB_ACTIONS'))


def pid_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == 'nt':
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return k32.GetLastError() == 5        # acceso denegado: existe, no es nuestro
        try:
            codigo = ctypes.c_ulong()
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(codigo))) and codigo.value == 259   # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def leer_cerrojo(ruta: Path) -> dict | None:
    try:
        datos = json.loads(ruta.read_text(encoding='utf-8'))
        return datos if isinstance(datos, dict) else None
    except (OSError, ValueError):
        return None


def _ahora(dir_: Path | None = None) -> float:
    """Segundos epoch sin leer el reloj en código (la cadena de build solo lo lee en site_today):
    la hora del sistema de ficheros al tocar un testigo."""
    d = dir_ or directorio()
    try:
        d.mkdir(parents=True, exist_ok=True)
        testigo = d / '.reloj'
        testigo.touch()
        os.utime(testigo, None)
        return testigo.stat().st_mtime
    except OSError:
        return 0.0   # sin reloj no se juzga la edad: decide solo si el pid sigue vivo


def es_rancio(datos: dict | None, ahora: float | None = None) -> bool:
    """Sin contenido legible, con pid muerto o demasiado viejo."""
    if not datos:
        return True
    try:
        pid = int(datos.get('pid', 0))
        desde = float(datos.get('desde', 0))
    except (TypeError, ValueError):
        return True
    if (ahora if ahora is not None else _ahora()) - desde > TECHO_RANCIO_S:
        return True
    return not pid_vivo(pid)


def duraciones(dir_: Path | None = None) -> dict:
    try:
        datos = json.loads(((dir_ or directorio()) / 'duraciones.json').read_text(encoding='utf-8'))
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def registrar_duracion(clave: str, segundos: float, dir_: Path | None = None) -> None:
    d = dir_ or directorio()
    try:
        d.mkdir(parents=True, exist_ok=True)
        datos = duraciones(d)
        datos[clave] = round(segundos, 1)
        (d / 'duraciones.json').write_text(json.dumps(datos, indent=1), encoding='utf-8')
    except OSError:
        pass   # registrar no debe tumbar un build


def tope_s(clave: str = 'build-pesado', defecto: float = DURACION_POR_DEFECTO_S, minimo: float = 30,
           dir_: Path | None = None) -> float:
    """Doble de la duración anterior de `clave` (o del defecto sin historial); nunca menos de `minimo`."""
    return max(minimo, 2 * float(duraciones(dir_).get(clave) or defecto))


def _quitar(ruta: Path) -> None:
    with contextlib.suppress(OSError):
        ruta.unlink()


def _tomar(ruta: Path, datos: dict) -> bool:
    """Crea el fichero de forma atómica; False si ya existe."""
    try:
        fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(datos, f)
    return True


class Ocupado(Exception):
    """Se superó el tope de espera con el cerrojo en manos de otro."""

    def __init__(self, dueno: dict, esperado: float, tope: float):
        super().__init__(f'{dueno.get("pid")}/{dueno.get("worktree")}')
        self.dueno, self.esperado, self.tope = dueno, esperado, tope


def adquirir(orden: str, *, dir_: Path | None = None, tope: float | None = None, aviso_s: float = AVISO_S,
             sondeo_s: float = 1.0, salida=sys.stderr) -> dict:
    d = dir_ or directorio()
    d.mkdir(parents=True, exist_ok=True)
    ruta = d / 'build-pesado.lock'
    mio = {'pid': os.getpid(), 'worktree': str(RAIZ), 'orden': orden, 'desde': _ahora(d)}
    limite = tope if tope is not None else tope_s(dir_=d)
    inicio = ultimo_aviso = time.monotonic()
    primera = True
    while True:
        if _tomar(ruta, mio):
            return mio
        dueno = leer_cerrojo(ruta)
        if es_rancio(dueno):
            _quitar(ruta)
            continue
        ahora = time.monotonic()
        if ahora - inicio >= limite:
            raise Ocupado(dueno or {}, ahora - inicio, limite)
        if primera or ahora - ultimo_aviso >= aviso_s:
            print(f'ESPERANDO BUILD PESADO DE {dueno.get("pid")}/{dueno.get("worktree")} '
                  f'({dueno.get("orden")}, desde hace {max(0, _ahora(d) - float(dueno.get("desde") or 0)):.0f} s; espero {ahora - inicio:.0f} s de un tope de '
                  f'{limite:.0f} s)', file=salida, flush=True)
            primera, ultimo_aviso = False, ahora
        time.sleep(sondeo_s)


@contextlib.contextmanager
def cerrojo(orden: str, **kw):
    """`with cerrojo('build-x'):` envuelve un build pesado. Sin efecto en CI ni dentro de un hijo del dueño."""
    if en_ci():
        yield
        return
    d = kw.get('dir_') or directorio()
    actual = leer_cerrojo(d / 'build-pesado.lock')
    heredado = os.environ.get(ENV_DUENO)
    if heredado and actual and str(actual.get('pid')) == heredado and not es_rancio(actual):
        yield   # mi padre ya lo tiene
        return
    try:
        adquirir(orden, **kw)
    except Ocupado as e:
        if os.environ.get(ENV_LLAMANTE) in PUERTAS:
            print(f'BUILD DELEGADO A ACTIONS: usa regenerar-pr (el build pesado de {e} sigue tras {e.esperado:.0f} s; '
                  f'tope {e.tope:.0f} s = el doble del build anterior)', file=kw.get('salida', sys.stderr), flush=True)
            raise SystemExit(0) from None
        print(f'BUILD PESADO OCUPADO: {e} lo tiene desde hace más de {e.tope:.0f} s (el doble del build anterior); '
              f'vuelve a lanzarlo o usa regenerar-pr', file=kw.get('salida', sys.stderr), flush=True)
        raise SystemExit(SALIDA_OCUPADO) from None
    previo = os.environ.get(ENV_DUENO)
    os.environ[ENV_DUENO] = str(os.getpid())
    t0 = time.monotonic()
    try:
        yield
        registrar_duracion('build-pesado', time.monotonic() - t0, d)
    finally:
        if previo is None:
            os.environ.pop(ENV_DUENO, None)
        else:
            os.environ[ENV_DUENO] = previo
        dueno = leer_cerrojo(d / 'build-pesado.lock')
        if dueno and dueno.get('pid') == os.getpid():
            _quitar(d / 'build-pesado.lock')


def matar_arbol(proc: subprocess.Popen) -> None:
    """Termina un hijo propio y sus nietos (taskkill /T en Windows)."""
    if os.name == 'nt':
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True, check=False)
    else:
        proc.kill()


def main(argv: list[str]) -> int:
    """`python scripts/cerrojo_build_pesado.py estado`: quién tiene el cerrojo y el tope actual."""
    d = directorio()
    datos = leer_cerrojo(d / 'build-pesado.lock')
    print(f'directorio: {d}')
    print('cerrojo: ' + ('libre' if not datos else f'{datos} ({"RANCIO" if es_rancio(datos) else "vivo"})'))
    print(f'duraciones: {duraciones(d)}; tope de espera: {tope_s(dir_=d):.0f} s')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
