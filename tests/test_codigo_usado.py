"""La cola de textos solo se rehace si cambia el código que usa, no por maquetar la web (31/12)."""
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from codigo_usado import parte_usada, usos_de  # noqa: E402

spec = importlib.util.spec_from_file_location('rt_codigo_usado', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

MODULO = '''"""Cabecera."""
import re
TABLA = {'a': 1}
TABLA.update(b=2)
LIMITE = 3
def base(x): return x * LIMITE
def usada(x): return base(x) + TABLA['a']
def pagina(x): return '<p>' + str(x)
if __name__ == '__main__':
    pagina(1)
'''


class CodigoUsado(unittest.TestCase):
    def cambia(self, antes, despues):
        self.assertIn(antes, MODULO)
        return parte_usada(MODULO, {'usada'}) != parte_usada(MODULO.replace(antes, despues), {'usada'})

    def test_lo_que_no_se_usa_no_cambia_la_huella(self):
        self.assertFalse(self.cambia("'<p>'", "'<div>'"))
        self.assertFalse(self.cambia('Cabecera', 'Otra'))
        self.assertFalse(self.cambia('LIMITE = 3', 'LIMITE = 3  # comentario'))
        self.assertFalse(self.cambia('    pagina(1)', '    pagina(2)'))

    def test_lo_que_se_usa_aunque_sea_de_lejos_si(self):
        self.assertTrue(self.cambia("TABLA['a']", "TABLA['b']"))
        self.assertTrue(self.cambia('x * LIMITE', 'x + LIMITE'))
        self.assertTrue(self.cambia('LIMITE = 3', 'LIMITE = 4'))
        self.assertTrue(self.cambia('b=2', 'a=2'))

    def test_un_nombre_que_no_aparece_cuenta_el_fichero_entero(self):
        self.assertEqual(parte_usada(MODULO, {'no_existe'}), MODULO.encode())

    def test_la_cola_no_mira_la_maquetacion_del_catalogo(self):
        propio = (ROOT / 'scripts/reading-texts.py').read_bytes()
        codigo = (ROOT / 'scripts/build-reading-catalogue.py').read_bytes()
        huella = rt.codigo_del_catalogo(codigo, propio)
        self.assertEqual(huella, rt.codigo_del_catalogo(codigo.replace(b'catalogue-static-note', b'otra-clase'), propio))
        for nombre in usos_de(propio, 'catalogue'):
            self.assertIn(nombre.encode(), huella)
        self.assertIn(huella, rt.CODIGO_AL_ARRANCAR)
        self.assertNotEqual(huella, codigo)


if __name__ == '__main__':
    unittest.main()
