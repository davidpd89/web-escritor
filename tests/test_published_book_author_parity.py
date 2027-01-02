import json
import unittest
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402
from reading_intake_core import display_author_page  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

class BookEntities(HTMLParser):
    SOLO = ('script',)

    def __init__(self):
        super().__init__()
        self.active = False
        self.buffer = []
        self.books = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self.active = True
            self.buffer = []

    def handle_data(self, text):
        if self.active:
            self.buffer.append(text)

    def handle_endtag(self, tag):
        if tag == 'script' and self.active:
            document = json.loads(''.join(self.buffer))
            self.books.extend(e for e in document.get('@graph', [document]) if e.get('@type') in ('Book', ['Book', 'Product']))
            self.active = False

class PublishedAuthorParity(unittest.TestCase):
    def test_authors_match_master_catalogue(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        checked = 0
        for book in data['libros']:
            if not portada_provisional.en_la_web(book):
                continue
            page = ROOT / 'recomendaciones/libros' / book['slug'] / 'index.html'
            with self.subTest(page=str(page)):
                self.assertTrue(page.is_file(), f'{page}: falta ficha')
                parser = BookEntities()
                parser.feed(page.read_text(encoding='utf-8'))
                self.assertEqual(len(parser.books), 1, f'{page}: entidad Book ausente o duplicada')
                raw = parser.books[0].get('author', [])
                if isinstance(raw, dict):
                    raw = [raw]
                actual = [a.get('name') if isinstance(a, dict) else a for a in raw]
                expected = [display_author_page(n) for n in book['autores']]  # como lo pinta la web (#2936)
                self.assertCountEqual(actual, expected, f'{page}: autores {actual!r} distintos de {expected!r}')
                checked += 1
        self.assertGreater(checked, 0, 'No se revisó ninguna autoría')

if __name__ == '__main__':
    unittest.main()
