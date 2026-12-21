import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_reading_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def libro(id_, fecha, provisional):
    return {'id': id_, 'titulo': id_, 'fecha_publicacion': fecha, 'fecha_actualizacion': fecha,
            'portada_fuente_url': 'https://www.amazon.es/dp/X' if provisional else 'https://m.media-amazon.com/x.jpg',
            'autorizacion_o_base_uso': 'Portada tipográfica propia' if provisional else ''}


class CoverOrderTest(unittest.TestCase):
    def test_books_without_cover_go_after_the_default_view(self):
        # Los de portada provisional salen de la vista por defecto: van detrás de todos los que tienen portada.
        books = [libro('a-sin', '2026-12-12', True), libro('b-con', '2026-12-12', False),
                 libro('c-sin', '2026-12-12', True), libro('d-con', '2026-12-11', False)]
        ids = [b['id'] for b in builder.hub_context({'categorias': []}, books)['books']]
        self.assertEqual(ids[:2], ['b-con', 'd-con'])
        self.assertEqual(set(ids[2:]), {'a-sin', 'c-sin'})


if __name__ == '__main__':
    unittest.main()
