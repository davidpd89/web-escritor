import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from contrato_libros import incumplen  # noqa: E402
from reparar_en_origen import detecta_basura_fuente  # noqa: E402


class SinBasuraDeLaFuente(unittest.TestCase):
    def test_ningun_titulo_ni_autor_publicado_trae_null_ni_error_de_hoja(self):
        # Mismo detector que el reparador de entrada (reparar_en_origen.basura_fuente): lo que se rechaza aquí es
        # exactamente lo que se repara al entrar el dato. 15/12/2026: 5 fichas con «: null», «#¡REF!» o «NULL».
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(catalogue['libros'])
        incumplen('basura de la fuente (null, #¡REF!)',
                  {b['id']: motivo for b in catalogue['libros'] if (motivo := detecta_basura_fuente(b))})


if __name__ == '__main__':
    unittest.main()
