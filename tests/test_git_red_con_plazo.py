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
            if (dueno, nombre) == ('proceso', 'red') or (con_plazo and not directa) or nombre == 'Popen':
                continue
            malas.append(f'{fichero.relative_to(raiz).as_posix()}:{nodo.lineno} {nombre}({palabras[:4]})')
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

    def test_red_al_vencer_devuelve_vencido_sin_lanzar(self):
        lento = [sys.executable, '-c', 'import time; time.sleep(30)']
        hecho = proceso.red(lento, timeout=1)
        self.assertEqual(hecho.returncode, proceso.VENCIDO)
        with self.assertRaises(subprocess.CalledProcessError):
            proceso.red(lento, timeout=1, check=True)

    def test_red_devuelve_la_salida(self):
        hecho = proceso.red([sys.executable, '-c', 'print("ok")'], capture_output=True, text=True, check=True)
        self.assertEqual(hecho.stdout.strip(), 'ok')


if __name__ == '__main__':
    unittest.main()
