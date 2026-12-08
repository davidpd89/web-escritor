"""Ningún script usa un nombre global que no define ni importa (08/12, #1938).

`reading_intake_pipeline.py` llamaba a `author_index` sin importarlo: NameError en cada libro de la ingesta, que
los contratos solo vieron al ejecutar ese camino. symtable (stdlib) ve los nombres libres de cada función sin
ejecutar nada; Ruff/Pyflakes lo harían también, pero aquí no son dependencia de los contratos.
"""
from pathlib import Path
import builtins
import symtable
import unittest

RAIZ = Path(__file__).resolve().parents[1]
CARPETAS = ('scripts', 'tests', 'qa')
SIEMPRE = set(dir(builtins)) | {'__file__', '__name__', '__doc__', '__spec__', '__builtins__', '__loader__',
                                '__package__', '__path__', '__annotations__', '__dict__', '__module__',
                                '__qualname__', '__class__'}


def libres(tabla):
    """Nombres globales implícitos (ni locales ni de un ámbito envolvente) usados en tabla y sus hijas."""
    for hija in tabla.get_children():
        for s in hija.get_symbols():
            if s.is_referenced() and s.is_global() and not s.is_declared_global():
                yield s.get_name()
        yield from libres(hija)


def no_definidos(fuente, nombre):
    modulo = symtable.symtable(fuente, nombre, 'exec')
    if '*' in fuente and 'import *' in fuente:
        return set()
    definidos = {s.get_name() for s in modulo.get_symbols()
                 if s.is_assigned() or s.is_imported() or s.is_namespace()}
    # `global x` dentro de una función también lo define en el módulo.
    definidos |= {s.get_name() for h in modulo.get_children() for s in h.get_symbols() if s.is_declared_global()}
    usados = set(libres(modulo)) | {s.get_name() for s in modulo.get_symbols() if s.is_referenced()}
    return usados - definidos - SIEMPRE


class NombresDefinidos(unittest.TestCase):
    def test_ningun_script_usa_un_nombre_sin_definir(self):
        fallos = {}
        for carpeta in CARPETAS:
            for py in sorted((RAIZ / carpeta).rglob('*.py')):
                if 'node_modules' in py.parts or '__pycache__' in py.parts:
                    continue
                malos = no_definidos(py.read_text(encoding='utf-8'), str(py))
                if malos:
                    fallos[str(py.relative_to(RAIZ))] = sorted(malos)
        self.assertEqual(fallos, {})

    def test_detecta_el_caso_de_1938(self):
        fuente = 'from m import a\n\ndef f():\n    return a(author_index())\n'
        self.assertEqual(no_definidos(fuente, 'x.py'), {'author_index'})

    def test_no_confunde_locales_ni_cierres(self):
        fuente = ('import os\nX = 1\n\ndef f(y):\n    z = y\n    def g():\n        return z + X\n'
                  '    return [w for w in os.sep], g\n\nclass C:\n    a = 1\n    def m(self):\n        return C\n')
        self.assertEqual(no_definidos(fuente, 'x.py'), set())


if __name__ == '__main__':
    unittest.main()
