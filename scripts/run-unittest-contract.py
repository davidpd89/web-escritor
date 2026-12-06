"""Ejecuta un contrato tests/test_*.py y devuelve 0 solo si de verdad pasó.

`python -m unittest discover` devuelve 5 («NO TESTS RAN») tanto si el fichero es un contrato que comprueba al
importarse como si setUpClass revienta antes de ejecutar nada (CPython #136442, arreglado en #136487 pero no en
3.12). La puerta aceptaba rc 5 y un fallo de preparación salía verde. Aquí se distinguen los dos casos.

Uso (siempre desde la raíz del repo): python scripts/run-unittest-contract.py tests/test_x.py
"""
from __future__ import annotations

import ast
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
    """Un contrato al importar tiene alguna sentencia que ejecute algo; un módulo vacío o de solo imports no.

    Las funciones `test_*` sueltas (estilo pytest) cuentan aquí mientras se pasan a pytest (CI-036).
    """
    for nodo in arbol.body:
        if isinstance(nodo, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.Pass)) or _es_main(nodo):
            continue
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if nodo.name.startswith('test'):
                return True
            continue
        if isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Constant):
            continue   # docstring
        if isinstance(nodo, ast.Expr) and ast.unparse(nodo.value).startswith('sys.path.'):
            continue
        if isinstance(nodo, (ast.Assign, ast.AnnAssign)) and not any(isinstance(n, ast.Call) for n in ast.walk(nodo)):
            continue   # constantes
        return True
    return False


def main(filename: str) -> int:
    path = Path(filename).resolve()
    if not path.is_file():
        print(f'ERROR: no existe {filename}', file=sys.stderr)
        return 1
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
