"""Ejecuta un contrato tests/test_*.py y devuelve 0 solo si de verdad pasó.

`python -m unittest discover` devuelve 5 («NO TESTS RAN») tanto si el fichero es un contrato que comprueba al
importarse como si setUpClass revienta antes de ejecutar nada (CPython #136442, arreglado en #136487 pero no en
3.12). La puerta aceptaba rc 5 y un fallo de preparación salía verde. Aquí se distinguen los dos casos.

Un módulo con funciones `test_*` sueltas (estilo pytest: fixtures como tmp_path o monkeypatch) va a pytest: unittest
no las ve y sin esto no se ejecutaban en ninguna parte de la CI (CI-036, 06/12). pytest da 5 si no recoge nada: falla.

Uso (siempre desde la raíz del repo): python scripts/run-unittest-contract.py tests/test_x.py
"""
from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from pathlib import Path

# Mismo sys.path inicial que `python -m unittest` desde la raíz (no la carpeta scripts/ de este fichero).
sys.path[0] = str(Path.cwd())


def _es_contrato_al_importar(path: Path) -> bool:
    module = sys.modules.get(path.stem)
    if module is None:
        return False
    if Path(getattr(module, '__file__', '') or '').resolve() != path:
        return False
    if any(isinstance(v, type) and issubclass(v, unittest.TestCase) for v in vars(module).values()):
        return False
    return _comprueba_algo(ast.parse(path.read_text(encoding='utf-8')))


def _es_main(nodo: ast.stmt) -> bool:
    return isinstance(nodo, ast.If) and '__main__' in ast.unparse(nodo.test)


def _comprueba_algo(arbol: ast.Module) -> bool:
    """Un contrato al importar tiene alguna sentencia que ejecute algo; un módulo vacío o de solo imports no."""
    for nodo in arbol.body:
        if isinstance(nodo, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.Pass, ast.FunctionDef,
                             ast.AsyncFunctionDef)) or _es_main(nodo):
            continue
        if isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Constant):
            continue   # docstring
        if isinstance(nodo, ast.Expr) and ast.unparse(nodo.value).startswith('sys.path.'):
            continue
        if isinstance(nodo, (ast.Assign, ast.AnnAssign)) and not any(isinstance(n, ast.Call) for n in ast.walk(nodo)):
            continue   # constantes
        return True
    return False


def _es_estilo_pytest(path: Path) -> bool:
    try:
        arbol = ast.parse(path.read_text(encoding='utf-8'))
    except SyntaxError:
        return False   # unittest lo importa y da el error de sintaxis como fallo
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test')
               for n in arbol.body)


def _pytest(path: Path) -> int:
    try:
        import pytest  # noqa: F401  (solo comprobar que está: scripts/requirements.txt)
    except ImportError:
        print('ERROR: el contrato es estilo pytest y pytest no está instalado (scripts/requirements.txt)', file=sys.stderr)
        return 1
    # Salida capturada y reenviada: heredada, en Windows se perdía y el log del contrato quedaba vacío.
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', str(path)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', check=False)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    rc = r.returncode
    if rc == 5:
        print('ERROR: pytest no recogió ningún test', file=sys.stderr)
    return 0 if rc == 0 else 1


def main(filename: str) -> int:
    path = Path(filename).resolve()
    if not path.is_file():
        print(f'ERROR: no existe {filename}', file=sys.stderr)
        return 1
    if _es_estilo_pytest(path):
        return _pytest(path)
    suite = unittest.TestLoader().discover(str(path.parent), pattern=path.name)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        return 1
    if result.testsRun or result.skipped:
        return 0
    if _es_contrato_al_importar(path):
        print('OK: contrato ejecutado al importar')
        return 0
    print('ERROR: no se ejecutó ningún contrato', file=sys.stderr)
    return 1


if __name__ == '__main__':
    if len(sys.argv) != 2:
        print('uso: run-unittest-contract.py tests/test_x.py', file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
