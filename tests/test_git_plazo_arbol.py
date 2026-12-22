"""git con plazo: al vencer cae el árbol entero, no solo el hijo directo (22/12).

En Windows `git` es un envoltorio que lanza el git.exe real como nieto; `subprocess.run(timeout=)` mataba solo el
envoltorio y el `git fetch` seguía vivo. Los bucles de textos acumularon 16 fetch huérfanos en dos horas que se
pisaban entre sí. Clase cubierta: proceso.run mata el árbol y ningún script llama a git con subprocess y timeout.

Y la otra mitad (22/12, 05:18): un `git fetch` sin plazo de catalogo_estado.leer() se quedó parado en su rev-list y las
fichas de autor no escribieron en una hora. Ninguna orden de red de git (fetch, ls-remote, push, pull, clone) va por
subprocess: proceso.git_red le pone plazo y, al vencer, devuelve un fallo de red más.
"""
import ast
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts' / 'ci'))
import proceso  # noqa: E402

SUBPROCESO = {'run', 'check_output', 'check_call', 'call'}
ORDENES_RED = {'fetch', 'ls-remote', 'push', 'pull', 'clone'}


def llamadas_git_de_red(fuente):
    """Líneas con subprocess.<run|check_output|…>(['git', …, <orden de red>, …]), con plazo o sin él."""
    for nodo in ast.walk(ast.parse(fuente)):
        if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute)
                and isinstance(nodo.func.value, ast.Name) and nodo.func.value.id == 'subprocess'
                and nodo.func.attr in SUBPROCESO and nodo.args and isinstance(nodo.args[0], ast.List)):
            continue
        elts = nodo.args[0].elts
        if not (elts and isinstance(elts[0], ast.Constant) and elts[0].value == 'git'):
            continue
        # la orden va tras las opciones globales (-C dir, -c clave=valor): basta con mirar las primeras
        if ORDENES_RED & {e.value for e in elts[1:5] if isinstance(e, ast.Constant)}:
            yield nodo.lineno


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


    def test_ninguna_orden_de_red_de_git_va_sin_plazo(self):
        malos = []
        for ruta in sorted((RAIZ / 'scripts').rglob('*.py')):
            for linea in llamadas_git_de_red(ruta.read_text(encoding='utf-8')):
                malos.append(f'{ruta.relative_to(RAIZ)}:{linea}')
        self.assertEqual(malos, [], 'usa scripts/ci/proceso.git_red: un fetch sin plazo puede no volver nunca')

    def test_la_guarda_de_red_detecta_la_clase(self):
        self.assertEqual(list(llamadas_git_de_red("subprocess.run(['git', '-C', d, 'fetch', 'origin'])")), [1])
        self.assertEqual(list(llamadas_git_de_red("subprocess.check_output(['git', 'ls-remote'], timeout=9)")), [1])
        self.assertEqual(list(llamadas_git_de_red("subprocess.run(['git', 'status'])")), [])
        self.assertEqual(list(llamadas_git_de_red("proceso.git_red(['git', 'fetch'])")), [])

    def test_git_red_al_vencer_es_un_fallo_de_red(self):
        colgado = [sys.executable, '-c', 'import time; time.sleep(30)']
        r = proceso.git_red(colgado, timeout=1, capture_output=True, text=True)
        self.assertEqual(r.returncode, proceso.VENCIDO)
        self.assertIn('sin respuesta', r.stderr)
        with self.assertRaises(subprocess.CalledProcessError):
            proceso.git_red(colgado, timeout=1, capture_output=True, check=True)

    def test_run_pasa_la_entrada(self):
        eco = [sys.executable, '-c', 'import sys; sys.stdout.write(sys.stdin.read().upper())']
        self.assertEqual(proceso.run(eco, timeout=30, input=b'oid', capture_output=True).stdout, b'OID')

    def test_catalogo_estado_habla_con_github_con_plazo(self):
        sys.path.insert(0, str(RAIZ / 'scripts'))
        import catalogo_estado
        llamadas = []

        def git_red(cmd, **kw):
            llamadas.append(cmd[1])
            return subprocess.CompletedProcess(cmd, 0, b'', b'')
        with unittest.mock.patch.object(catalogo_estado.proceso, 'git_red', side_effect=git_red):
            for orden in sorted(catalogo_estado.ORDENES_RED):
                catalogo_estado.git(orden, 'origin')
            catalogo_estado.git('rev-parse', 'HEAD')
        self.assertEqual(llamadas, sorted(catalogo_estado.ORDENES_RED))


if __name__ == '__main__':
    unittest.main()
