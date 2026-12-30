"""Git de red (fetch, ls-remote, push, pull, clone) siempre con plazo y árbol entero (22/12/2026).

Un `git fetch` sin plazo colgó el bucle de fichas en catalogo_estado y, en Windows, `subprocess.run(timeout=)` solo
mata al lanzador git.exe: quedaban fetch huérfanos con la red y los cierres del repo compartido. Toda llamada directa
con lista literal ['git', …, '<orden de red>', …] pasa por scripts/ci/proceso.red (o lleva timeout= en un envoltorio
que ya mata el árbol)."""
from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts' / 'ci'))
import proceso  # noqa: E402

RED = {'fetch', 'push', 'pull', 'ls-remote', 'clone'}
SUBPROCESS = {'run', 'check_output', 'check_call', 'call'}


def llamadas_sin_plazo(raiz: Path) -> list[str]:
    malas = []
    for fichero in sorted((raiz / 'scripts').rglob('*.py')):
        try:
            arbol = ast.parse(fichero.read_text(encoding='utf-8'))
        except (SyntaxError, UnicodeDecodeError):
            continue
        de_subprocess = {a.asname or a.name for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)
                         and n.module == 'subprocess' for a in n.names if a.name in SUBPROCESS}
        for nodo in ast.walk(arbol):
            if not (isinstance(nodo, ast.Call) and nodo.args and isinstance(nodo.args[0], (ast.List, ast.Tuple))):
                continue
            palabras = [e.value for e in nodo.args[0].elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if not palabras or palabras[0] != 'git' or not RED & set(palabras):
                continue
            func = nodo.func
            nombre = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
            dueno = getattr(func.value, 'id', '') if isinstance(func, ast.Attribute) else ''
            directa = dueno == 'subprocess' or (not dueno and nombre in de_subprocess)
            con_plazo = any(k.arg == 'timeout' for k in nodo.keywords)
            if (dueno, nombre) in (('proceso', 'red'), ('proceso', 'git')) or (con_plazo and not directa) or nombre == 'Popen':
                continue
            malas.append(f'{fichero.relative_to(raiz).as_posix()}:{nodo.lineno} {nombre}({palabras[:4]})')
    return malas


def _orden_dinamica(lista) -> bool:
    """['git', <opciones>, X, ...] con X no literal: un envoltorio que puede lanzar cualquier orden (git(*args))."""
    elts = lista.elts
    if not elts or not (isinstance(elts[0], ast.Constant) and elts[0].value == 'git'):
        return False
    i = 1
    while i < len(elts):
        e = elts[i]
        if isinstance(e, ast.Constant) and isinstance(e.value, str) and e.value.startswith('-'):
            i += 2 if e.value in ('-C', '-c') else 1
            continue
        return not (isinstance(e, ast.Constant) and isinstance(e.value, str))
    return False


def _nombre(func) -> tuple[str, str]:
    if isinstance(func, ast.Attribute):
        return getattr(func.value, 'id', ''), func.attr
    return '', getattr(func, 'id', '')


def envoltorios_sin_plazo(raiz: Path) -> list[str]:
    """Envoltorios `def git(*args): subprocess.run(['git', *args])` llamados con una orden de red (24/12/2026: 77 min
    de publicación de textos parada en un git('fetch', ...)). Deben pasar por proceso.git o proceso.red, o llevar
    timeout= en un ejecutor que no sea subprocess directo (que en Windows solo mata al lanzador)."""
    malas = []
    for fichero in sorted((raiz / 'scripts').rglob('*.py')):
        try:
            arbol = ast.parse(fichero.read_text(encoding='utf-8'))
        except (SyntaxError, UnicodeDecodeError):
            continue
        de_subprocess = {a.asname or a.name for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)
                         and n.module == 'subprocess' for a in n.names if a.name in SUBPROCESS}
        definidas = {n.name for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        de_red = {_nombre(n.func)[1]: n.args[0].value for n in ast.walk(arbol) if isinstance(n, ast.Call) and n.args
                  and isinstance(n.args[0], ast.Constant) and n.args[0].value in RED}
        inyectadas = set(de_red) - definidas   # git=... recibido como parámetro: no se sabe cuál es
        pasadas = {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - {
            _nombre(n.func)[1] for n in ast.walk(arbol) if isinstance(n, ast.Call)} if inyectadas else set()
        vistos = set()
        for funcion in ast.walk(arbol):
            if not isinstance(funcion, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            listas = {d.id: n.value for n in ast.walk(funcion) if isinstance(n, ast.Assign)
                      and isinstance(n.value, (ast.List, ast.Tuple)) for d in n.targets if isinstance(d, ast.Name)}
            for nodo in ast.walk(funcion):
                if not (isinstance(nodo, ast.Call) and nodo.args) or nodo.lineno in vistos:
                    continue
                lista = listas.get(nodo.args[0].id) if isinstance(nodo.args[0], ast.Name) else nodo.args[0]
                if not isinstance(lista, (ast.List, ast.Tuple)) or not _orden_dinamica(lista):
                    continue
                dueno, nombre = _nombre(nodo.func)
                directa = dueno == 'subprocess' or (not dueno and nombre in de_subprocess)
                con_plazo = any(k.arg == 'timeout' for k in nodo.keywords)
                if (dueno == 'proceso' and nombre in ('git', 'red')) or (con_plazo and not directa):
                    continue
                llamada = funcion.name if funcion.name in de_red else (
                    next(iter(inyectadas)) if funcion.name in pasadas else '')
                if llamada:
                    vistos.add(nodo.lineno)
                    malas.append(f'{fichero.relative_to(raiz).as_posix()}:{nodo.lineno} {funcion.name}: '
                                 f"{nombre}(['git', *...]) sin plazo y llamado con {llamada}('{de_red[llamada]}')")
    return malas


class GitRedConPlazo(unittest.TestCase):
    def test_ninguna_orden_git_de_red_sin_plazo(self):
        self.assertEqual(llamadas_sin_plazo(ROOT), [], 'usar proceso.red([...]) (scripts/ci/proceso.py)')

    def test_la_guarda_ve_el_caso_del_22_12(self):
        tmp = ROOT / '.local' / 'test-git-red'
        (tmp / 'scripts').mkdir(parents=True, exist_ok=True)
        (tmp / 'scripts' / 'x.py').write_text(
            "import subprocess\nsubprocess.run(['git', 'fetch', '-q', 'origin'], timeout=60)\n"
            "proceso.red(['git', 'fetch', 'origin'])\n", encoding='utf-8')
        self.assertEqual(llamadas_sin_plazo(tmp), ["scripts/x.py:2 run(['git', 'fetch', '-q', 'origin'])"])

    def test_ningun_envoltorio_git_de_red_sin_plazo(self):
        self.assertEqual(envoltorios_sin_plazo(ROOT), [], 'el envoltorio debe usar proceso.git([...])')

    def test_la_guarda_ve_el_envoltorio_del_24_12(self):
        tmp = ROOT / '.local' / 'test-git-red-envoltorio'
        (tmp / 'scripts').mkdir(parents=True, exist_ok=True)
        (tmp / 'scripts' / 'x.py').write_text(
            "import subprocess\n"
            "def git(*args):\n    return subprocess.run(['git', *args], check=True, capture_output=True)\n"
            "def _git(orden, *datos):\n    comando = ['git', orden, '-q', *datos]\n"
            "    return subprocess.run(comando, check=True, timeout=60)\n"
            "def bien(*args):\n    return proceso.git(['git', *args], check=True)\n"
            "def local(*args):\n    return subprocess.run(['git', *args])\n"
            "git('fetch', '-q', 'origin', 'main')\n_git('push', 'origin')\nbien('fetch')\nlocal('status')\n",
            encoding='utf-8')
        self.assertEqual(envoltorios_sin_plazo(tmp), [
            "scripts/x.py:3 git: run(['git', *...]) sin plazo y llamado con git('fetch')",
            "scripts/x.py:6 _git: run(['git', *...]) sin plazo y llamado con _git('push')"])

    def test_git_elige_red_o_local(self):
        self.assertEqual(proceso.orden_git(['git', '-C', 'd', '-c', 'a=b', 'fetch', 'origin']), 'fetch')
        self.assertEqual(proceso.orden_git(['git', 'status']), 'status')
        vistos = []
        with mock.patch.object(proceso, 'run', lambda cmd, timeout=None, **kw: vistos.append(timeout) or
                               subprocess.CompletedProcess(cmd, 0)):
            proceso.git(['git', '-C', 'd', 'push', 'origin'])
            proceso.git(['git', 'fetch'], timeout=30)
            proceso.git(['git', 'status'])
        self.assertEqual(vistos, [proceso.PLAZO_RED, 30, None])   # de red siempre con plazo; local, el que se dé
        with self.assertRaises(subprocess.CalledProcessError):   # mismo fallo que subprocess.run(check=True)
            proceso.git(['git', 'cat-file', '-t', 'no-existe-esta-ref'], cwd=ROOT, check=True, capture_output=True)

    def test_red_al_vencer_devuelve_vencido_sin_lanzar(self):
        lento = [sys.executable, '-c', 'import time; time.sleep(30)']
        hecho = proceso.red(lento, timeout=1)
        self.assertEqual(hecho.returncode, proceso.VENCIDO)
        with self.assertRaises(subprocess.CalledProcessError):
            proceso.red(lento, timeout=1, check=True)

    def test_red_repite_solo_si_se_pide_y_hasta_que_sale(self):
        codigos = [128, proceso.VENCIDO, 0]

        def falso(cmd, timeout=None, **kw):
            rc = codigos.pop(0)
            if rc == proceso.VENCIDO:
                raise subprocess.TimeoutExpired(cmd, timeout)
            return subprocess.CompletedProcess(cmd, rc)
        with mock.patch.object(proceso, 'run', falso), mock.patch.object(proceso, 'PAUSA_RED', 0):
            self.assertEqual(proceso.red(['git', 'fetch'], intentos=3, check=True).returncode, 0)
            codigos[:] = [128, 0]
            self.assertEqual(proceso.red(['git', 'push']).returncode, 128)   # sin pedirlo, una sola vez
            codigos[:] = [128, 128, 0]
            with self.assertRaises(subprocess.CalledProcessError):
                proceso.red(['git', 'fetch'], intentos=2, check=True)

    def test_red_devuelve_la_salida(self):
        hecho = proceso.red([sys.executable, '-c', 'print("ok")'], capture_output=True, text=True, check=True)
        self.assertEqual(hecho.stdout.strip(), 'ok')


if __name__ == '__main__':
    unittest.main()
