import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_catalogue_author_faq', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ASIN_URL = 'https://www.amazon.es/dp/8412345678?tag=davidporto-21'


class AuthorFaqTest(unittest.TestCase):
    """Prueba en vivo GPT 15/12: la FAQ de autor decía que el botón abría «la ficha de uno de sus libros» (va a Amazon)
    y presentaba como «última publicación en España» lo que solo es lo más reciente del catálogo."""

    def faq(self, books, author=None):
        return dict(m.author_faq(author or {'nombre': 'Ana Prueba'}, books, [], '2026-12-15'))

    def test_book_button_names_the_amazon_book_it_opens(self):
        books = [{'titulo': 'Viejo', 'fecha_publicacion': '2020-01-01', 'url_amazon_afiliada': ASIN_URL},
                 {'titulo': 'Nuevo', 'fecha_publicacion': '2025-05-05', 'url_amazon_afiliada': ASIN_URL.replace('8412345678', '8412345686')}]
        self.assertEqual(m.amazon_author_label({'nombre': 'Ana Prueba'}, books), 'Un libro en Amazon')
        answer = self.faq(books)['¿Dónde comprar los libros de Ana Prueba?']
        self.assertNotIn('ficha de uno de sus libros', answer)
        self.assertIn('abre en Amazon.es «Nuevo»', answer)
        self.assertIn('8412345686', m.amazon_author_destination({'nombre': 'Ana Prueba'}, books))

    def test_latest_edition_is_scoped_to_the_catalogue(self):
        books = [{'titulo': 'Nuevo', 'fecha_publicacion': '2025-05-05', 'isbn13': '9788412345674'}]
        answer = self.faq(books)['¿Cuál es el último libro de Ana Prueba publicado en España?']
        self.assertTrue(answer.startswith('En este catálogo, la edición más reciente es «Nuevo»'), answer)


if __name__ == '__main__':
    unittest.main()
