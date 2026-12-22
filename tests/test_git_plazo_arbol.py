"""git con plazo: al vencer cae el árbol entero, no solo el hijo directo (22/12).

En Windows `git` es un envoltorio que lanza el git.exe real como nieto; `subprocess.run(timeout=)` mataba solo el
envoltorio y el `git fetch` seguía vivo. Los bucles de textos acumularon 16 fetch huérfanos en dos horas que se
pisaban entre sí. Clase cubierta: proceso.run mata el árbol y ningún script llama a git con subprocess y timeout.
"""
import ast
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts' / 'ci'))
import proceso  # noqa: E402

SUBPROCESO = {'run', 'check_output', 'check_call', 'call'}


def llamadas_git_con_plazo(fuente):
    """Líneas con subprocess.<run|check_output|…>(['git', …], timeout=…)."""
    for nodo in ast.walk(ast.parse(fuente)):
        if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute)
                and isinstance(nodo.func.value, ast.Name) and nodo.func.value.id == 'subprocess'
                and nodo.func.attr in SUBPROCESO and nodo.args):
            continue
        cmd = nodo.args[0]
        if (isinstance(cmd, ast.List) and cmd.elts and isinstance(cmd.elts[0], ast.Constant)
                and cmd.elts[0].value == 'git' and any(k.arg == 'timeout' for k in nodo.keywords)):
            yield nodo.lineno


class GitPlazoArbolTest(unittest.TestCase):
    def test_al_vencer_muere_tambien_el_nieto(self):
        with tempfile.TemporaryDirectory() as tmp:
            marca = Path(tmp) / 'nieto-vivo'
            nieto = f'import time, pathlib; time.sleep(3); pathlib.Path({str(marca)!r}).write_text("x")'
            hijo = f'import subprocess, sys; subprocess.run([sys.executable, "-c", {nieto!r}])'
            with self.assertRaises(subprocess.TimeoutExpired):
                proceso.run([sys.executable, '-c', hijo], timeout=1)
            time.sleep(4)
            self.assertFalse(marca.exists(), 'el nieto sobrevivió al plazo')

    def test_mismo_contrato_que_subprocess_run(self):
        r = proceso.run([sys.executable, '-c', 'print("hola")'], timeout=30, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'hola'))
        with self.assertRaises(subprocess.CalledProcessError):
            proceso.run([sys.executable, '-c', 'raise SystemExit(3)'], timeout=30, check=True)

    def test_ningun_script_llama_a_git_con_subprocess_y_plazo(self):
        malos = []
        for ruta in sorted((RAIZ / 'scripts').rglob('*.py')):
            for linea in llamadas_git_con_plazo(ruta.read_text(encoding='utf-8')):
                malos.append(f'{ruta.relative_to(RAIZ)}:{linea}')
        self.assertEqual(malos, [], 'usa scripts/ci/proceso.run: subprocess deja vivo el git.exe nieto al vencer')

    def test_la_guarda_detecta_la_clase(self):
        self.assertEqual(list(llamadas_git_con_plazo("subprocess.run(['git', 'fetch'], timeout=300)")), [1])
        self.assertEqual(list(llamadas_git_con_plazo("subprocess.run(['git', 'fetch'])")), [])


if __name__ == '__main__':
    unittest.main()
