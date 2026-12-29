import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import recursos_oficiales  # noqa: E402
from contrato_libros import incumplen  # noqa: E402


class RecursosOficialesPublicados(unittest.TestCase):
    def test_todo_recurso_publicado_cumple_el_contrato(self):
        # La misma regla que exige el constructor, antes de abrir la PR y nombrando el libro: la carga aparta ese libro
        # y publica el resto.
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(catalogue['libros'])
        incumplen('recursos oficiales inválidos',
                  {b['id']: '; '.join(fallos) for b in catalogue['libros'] if 'recursos_oficiales' in b
                   and (fallos := recursos_oficiales.errores(b['recursos_oficiales']))})


if __name__ == '__main__':
    unittest.main()
