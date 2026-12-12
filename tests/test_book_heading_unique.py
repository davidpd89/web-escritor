"""H1 de ficha: único en el catálogo. Los homónimos añaden lo que los distingue (autor, editorial, formato, ISBN)."""
import collections
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_catalogue_h1', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BookHeadingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)

    def test_ningun_h1_se_repite(self):
        headings = builder.book_headings(self.data)  # una vez: sin caché activa, cada llamada recorre el catálogo
        counts = collections.Counter(headings.get(b['id']) or builder.display_title(b['titulo']) for b in self.books)
        self.assertEqual([h for h, n in counts.items() if n > 1], [])

    def test_sin_homonimo_el_h1_es_el_titulo_limpio(self):
        titles = collections.Counter(builder.display_title(b['titulo']).casefold() for b in self.books)
        solo = next(b for b in self.books if titles[builder.display_title(b['titulo']).casefold()] == 1)
        self.assertNotIn(solo['id'], builder.book_headings(self.data))
        self.assertEqual(builder.book_heading(self.data, solo), builder.display_title(solo['titulo']))


if __name__ == '__main__':
    unittest.main()
