"""Ningún re.sub de scripts/ usa como reemplazo una cadena construida (CI-018 de la auditoría, 06/12).

re.sub interpreta las barras invertidas del reemplazo: un título «C:\\nuevo» metía un salto de línea en Pagefind y
«Ruta \\1» lanzaba «invalid group reference». Con datos dentro, el reemplazo va como función (lambda _m: ...).
"""
import ast
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def construidos(texto):
    """Llamadas re.sub/re.subn/patron.sub cuyo reemplazo se construye con datos (f-string, +, %, .format)."""
    malos = []
    for n in ast.walk(ast.parse(texto)):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ('sub', 'subn')):
            continue
        es_re = isinstance(n.func.value, ast.Name) and n.func.value.id == 're'
        args = n.args[1:] if es_re else n.args
        if args and isinstance(args[0], (ast.JoinedStr, ast.BinOp, ast.Call)):
            malos.append(n.lineno)
    return malos


class ReemplazoLiteralTest(unittest.TestCase):
    def test_detecta_la_clase(self):
        self.assertEqual(construidos('import re\nre.sub("a", "x" + t, s)\nP.sub(f"{t}", s)\n'), [2, 3])
        self.assertEqual(construidos('import re\nre.sub("a", lambda m: "x" + t, s)\nre.sub("a", "b", s)\n'), [])

    def test_scripts_sin_reemplazos_construidos(self):
        hallados = []
        for p in sorted((ROOT / 'scripts').rglob('*.py')):
            try:
                lineas = construidos(p.read_text(encoding='utf-8'))
            except SyntaxError:
                continue
            hallados += [f'{p.relative_to(ROOT).as_posix()}:{n}' for n in lineas]
        self.assertEqual(hallados, [], 'usa lambda _m: ... como reemplazo')

    def test_pagefind_respeta_barras_invertidas(self):
        spec = importlib.util.spec_from_file_location('bpi', ROOT / 'scripts' / 'build-pagefind-index.py')
        bpi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bpi)
        for label in ('C:\\nuevo', 'Ruta \\1', 'Una \\q prueba', 'A & "B"', 'Niño'):
            out = bpi.inject_registry_search_title('<html><head></head></html>', {'label': label})
            self.assertIn('content="' + bpi.html.escape(label, quote=True) + '"', out, label)


if __name__ == '__main__':
    unittest.main()
