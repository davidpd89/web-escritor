"""Cifras con punto de millar en los recuentos visibles (ronda 88, formato español).

Fallo: «Mostrando 97–192 de 1503 sellos» (páginas 2..N de un índice) y «Mostrando 25–48 de 1503 libros.» (páginas del
sello) salían sin punto mientras el resto del sitio dice «1.503 sellos», «26.125 libros». Clase: todo recuento
que el builder escribe a mano con str()/f-string sin pasar por `miles()`. Sin red.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from miles_es import miles  # noqa: E402

SOURCE = (ROOT / 'scripts' / 'build-reading-catalogue.py').read_text(encoding='utf-8')
SPEC = importlib.util.spec_from_file_location('brc_miles', ROOT / 'scripts' / 'build-reading-catalogue.py')
BRC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRC)


class MilesTests(unittest.TestCase):
    def test_miles_con_punto(self):
        self.assertEqual([miles(n) for n in (0, 7, 999, 1000, 3876, 26125, 1234567)], ['0', '7', '999', '1.000', '3.876', '26.125', '1.234.567'])

    def test_entradas_raras_no_rompen(self):
        self.assertEqual(miles('26125'), '26.125')
        self.assertEqual(miles(None), 'None')
        self.assertEqual(miles('n/d'), 'n/d')

    def test_rango_estatico_del_indice_lleva_miles(self):
        rows = [{'latest': 'x'}] * 3876
        self.assertEqual(BRC.hub_static_count(rows, 'autor', 'autores', False, 96, 96), 'Mostrando 97–192 de 3.876 autores')
        self.assertEqual(BRC.hub_static_count(rows, 'autor', 'autores', True, 0, 96), '3.876 autores')

    def test_ningun_recuento_de_rango_se_escribe_sin_miles(self):
        # «Mostrando X–Y de N»: cada cifra pasa por miles(); un str(count) suelto reabre el fallo.
        for linea in SOURCE.splitlines():
            if 'Mostrando' in linea and ('str(' in linea or "{len(" in linea):
                self.fail(f'recuento «Mostrando» sin miles(): {linea.strip()[:140]}')
        self.assertTrue(re.search(r"' de ' \+ miles\(count\) \+ ' libros\.", SOURCE), 'página del sello: «de N libros» con miles()')


if __name__ == '__main__':
    unittest.main()
