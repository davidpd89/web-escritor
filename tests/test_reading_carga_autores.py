"""La carga normaliza los autores de todo el catálogo antes de construir y de los contratos (08/12, run 47962134295).

Una ficha nueva cambiaba la grafía canónica de un libro ya publicado y el contrato «una persona por autor» paraba
la carga: apartar libros nuevos no corrige uno publicado.
"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_carga_autores', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)
publication = refresh.publisher.publication
NORMALIZA = 'scripts/normalize-reading-authors.py'


class Corte(Exception):
    """Para assemble en cuanto empieza el bucle de contratos."""


class CargaNormalizaAutores(unittest.TestCase):
    def test_normaliza_antes_de_construir_y_de_los_contratos(self):
        llamadas = []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        def construir(*_a, **_k):
            llamadas.append('contratos')
            raise Corte
        with patch.object(refresh, 'ROOT', Path(tmp.name)), \
             patch.object(publication, 'limite_del_job', return_value=24 * 3600.0), \
             patch.object(refresh.reading_quarantine, 'apply', return_value=[]), \
             patch.object(refresh, 'read_json', return_value={'libros': []}), \
             patch.object(refresh.catalogue_store, 'load', return_value={'libros': []}), \
             patch.object(refresh.subprocess, 'check_output', return_value=''), \
             patch.object(refresh, 'command', side_effect=lambda *a: llamadas.append(a[1])), \
             patch.object(refresh, 'contratos_antes_de_construir', side_effect=lambda q: (llamadas.append('contratos'), (q, None))[1]), \
             patch.object(refresh.materializar, 'construir', construir):
            with self.assertRaises(Corte):
                refresh.assemble({'new_books': ['a'], 'updated_books': [], 'stats': {}}, changed=True)
        self.assertIn(NORMALIZA, llamadas)
        self.assertLess(llamadas.index(NORMALIZA), llamadas.index('scripts/build-reading-catalogue.py'))
        self.assertLess(llamadas.index(NORMALIZA), llamadas.index('contratos'))

    def test_publica_el_registro_de_bajas_de_autores(self):
        # El normalizador anota las fichas retiradas; sin añadirlo, la PR de datos lo perdía.
        fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("'data/reading-author-retirements.json'", fuente)


if __name__ == '__main__':
    unittest.main()
