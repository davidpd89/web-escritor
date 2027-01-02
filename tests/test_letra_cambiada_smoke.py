"""Ninguna ficha enseña una letra convertida en signo («pa¡ses», «espa?ol»): la regla la deshace en todos sus campos (02/01/2027)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import reparar_en_origen  # noqa: E402
from contrato_libros import incumplen  # noqa: E402

REGLA = reparar_en_origen.REGLAS['letra_cambiada']


class LetraCambiada(unittest.TestCase):
    def test_se_repara_en_todos_los_campos_menos_en_las_direcciones(self):
        libro = {'id': 'isbn-9788417305550', 'titulo': 'T', 'edicion': 'Espa?ol', 'descripcion_breve': 'Los pa¡ses',
                 'otros_papeles': [{'papel': 'Prólogo', 'nombre': 'V?ctor Garc?a'}],
                 'formatos_compra': [{'url': 'https://www.amazon.es/dp/a?ca', 'formato': 'ebook'}]}
        self.assertIn('edicion', REGLA.detecta(libro) or '')
        reparar_en_origen.reparar_uno_a_uno([libro])
        self.assertEqual((libro['edicion'], libro['descripcion_breve'], libro['otros_papeles'][0]['nombre']), ('Español', 'Los países', 'Víctor García'))
        self.assertEqual(libro['formatos_compra'][0]['url'], 'https://www.amazon.es/dp/a?ca')
        self.assertIsNone(REGLA.detecta(libro))

    def test_ningun_libro_publicado_tiene_una_letra_cambiada(self):
        libros = catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
        self.assertTrue(libros)
        incumplen('letra con tilde convertida en otro signo',
                  {b['id']: motivo for b in libros if b.get('estado') == 'publicado' and (motivo := REGLA.detecta(b))})


if __name__ == '__main__':
    unittest.main()
