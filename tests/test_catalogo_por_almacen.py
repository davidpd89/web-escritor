"""Guardián (AST): el catálogo de lecturas se lee y escribe solo por scripts/reading_catalogue_store.py.

Desde #1702 va troceado en data/reading-catalogue/; data/reading-catalogue.json ya no existe en el árbol. Código que
lo abría directamente caía (la bisección de la carga: FileNotFoundError en el ensayo del 05/12) o, peor, dejaba de actuar sin
avisar (conservar_publicados miraba is_file() y la guarda contra encogimientos no hacía nada).
"""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PERMITIDOS = {'reading_catalogue_store.py'}
# Funciones que ya tratan las dos formas (único o en trozos) por su cuenta, sin importar el almacén.
AMBAS_FORMAS = {'check-catalogue-shrink.py:tree_catalogue'}
METODOS = {'read_bytes', 'read_text', 'write_bytes', 'write_text', 'is_file', 'open'}
FUNCIONES = {'read_json', 'write_changed', 'write_json', 'write_if_changed', 'open'}


def nombra_catalogo(nodo):
    for n in ast.walk(nodo):
        if isinstance(n, ast.Attribute) and n.attr == 'CATALOGUE':
            return True
        if isinstance(n, ast.Name) and n.id == 'CATALOGUE':
            return True
        if isinstance(n, ast.Constant) and n.value == 'data/reading-catalogue.json':
            return True
    return False


def accesos_directos(arbol):
    malos = []
    for func in ast.walk(arbol):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        rutas = {t.id for n in ast.walk(func) if isinstance(n, ast.Assign) and nombra_catalogo(n.value)
                 for t in n.targets if isinstance(t, ast.Name)}
        for n in ast.walk(func):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            directo = isinstance(f, ast.Attribute) and f.attr in METODOS and (
                (isinstance(f.value, ast.Name) and f.value.id in rutas) or nombra_catalogo(f.value))
            nombre = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) and f.attr in FUNCIONES else None
            por_funcion = nombre in FUNCIONES and n.args and (
                (isinstance(n.args[0], ast.Name) and n.args[0].id in rutas) or nombra_catalogo(n.args[0]))
            if directo or por_funcion:
                malos.append(f'{func.name}:{n.lineno}')
    return malos


class CatalogoPorAlmacenTest(unittest.TestCase):
    def test_ningun_script_abre_el_catalogo_sin_el_almacen(self):
        malos = []
        for path in sorted((ROOT / 'scripts').glob('*.py')):
            if path.name in PERMITIDOS:
                continue
            malos += [f'{path.name}:{m}' for m in accesos_directos(ast.parse(path.read_text(encoding='utf-8')))
                      if f'{path.name}:{m}'.rsplit(':', 1)[0] not in AMBAS_FORMAS]
        self.assertEqual(malos, [], 'usar reading_catalogue_store.load/save/exists/snapshot/restore')

    def test_el_guardian_detecta_las_formas_conocidas(self):
        for codigo in ('def f():\n    path = ROOT / reading_quarantine.CATALOGUE\n    return path.read_bytes()\n',
                       'def f():\n    p = ROOT / CATALOGUE\n    return p.is_file()\n',
                       "def f():\n    return read_json(ROOT / 'data/reading-catalogue.json')\n",
                       'def f(root):\n    path = root / CATALOGUE\n    write_changed(path, {})\n'):
            with self.subTest(codigo=codigo):
                self.assertTrue(accesos_directos(ast.parse(codigo)))
        self.assertFalse(accesos_directos(ast.parse(
            'def f():\n    path = ROOT / CATALOGUE\n    return catalogue_store.load(path)\n')))


if __name__ == '__main__':
    unittest.main()
