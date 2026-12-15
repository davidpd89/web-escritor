import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from contrato_libros import incumplen  # noqa: E402
from reparar_en_origen import fecha_publicacion_imposible  # noqa: E402


class FechaPublicacionPosible(unittest.TestCase):
    def test_ninguna_fecha_de_publicacion_pasa_de_un_ano_por_delante_de_hoy(self):
        # Mismo detector que el reparador de entrada (scripts/reparar_en_origen.py): lo que se rechaza aquí es
        # exactamente lo que se repara al entrar el dato.
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(catalogue['libros'])
        hoy = date.today()
        incumplen('fecha de publicación imposible',
                  {b['id']: motivo for b in catalogue['libros'] if (motivo := fecha_publicacion_imposible(b, hoy))})


if __name__ == '__main__':
    unittest.main()
