"""JSON-LD de ficha: la saga del texto propio del autor entra como BookSeries + ItemList (misma obra en otra edición cuenta)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_saga', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BookSagaTest(unittest.TestCase):
    def setUp(self):
        builder.AUTHOR_TEXTS.clear()
        builder.AUTHOR_TEXTS['ana'] = {'sagas': [{'nombre': 'Saga X', 'libros': ['El primero', 'El segundo (Bolsillo)']}]}
        self.authors = [{'nombre': 'Ana', 'slug': 'ana'}, {'nombre': 'Sin Texto', 'slug': 'otro'}]

    def tearDown(self):
        builder.AUTHOR_TEXTS.clear()

    def test_encuentra_la_saga_aunque_cambie_la_edicion(self):
        saga = builder.book_saga({'titulo': 'El segundo', 'autores': ['Ana']}, self.authors)
        self.assertEqual(saga['nombre'], 'Saga X')

    def test_sin_saga_o_sin_texto_devuelve_none(self):
        self.assertIsNone(builder.book_saga({'titulo': 'Otro libro', 'autores': ['Ana']}, self.authors))
        self.assertIsNone(builder.book_saga({'titulo': 'El primero', 'autores': ['Sin Texto']}, self.authors))
        self.assertIsNone(builder.book_saga({'titulo': 'El primero', 'autores': ['Desconocido']}, self.authors))


if __name__ == '__main__':
    unittest.main()
