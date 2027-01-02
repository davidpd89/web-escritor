import json
import unittest
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402
from reading_titles import display_title  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

class JSONLD(HTMLParser):
    SOLO = ('script',)

    def __init__(self):
        super().__init__()
        self.reading = False
        self.parts = []
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self.reading = True
            self.parts = []

    def handle_data(self, value):
        if self.reading:
            self.parts.append(value)

    def handle_endtag(self, tag):
        if tag == 'script' and self.reading:
            document = json.loads(''.join(self.parts))
            self.items.extend(document.get('@graph', [document]))
            self.reading = False

class BookTitleConsistency(unittest.TestCase):
    def test_published_titles_match_schema(self):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        count = 0
        for book in catalogue['libros']:
            if not portada_provisional.en_la_web(book):
                continue
            page = ROOT / 'recomendaciones/libros' / book['slug'] / 'index.html'
            with self.subTest(page=str(page)):
                self.assertTrue(page.is_file(), f'{page}: ficha inexistente')
                parser = JSONLD()
                parser.feed(page.read_text(encoding='utf-8'))
                entities = [item for item in parser.items if item.get('@type') in ('Book', ['Book', 'Product'])]
                self.assertEqual(len(entities), 1, f'{page}: entidad Book ausente o duplicada')
                # 08/12: name es el título limpio y el original queda en alternateName cuando difiere.
                shown = display_title(book['titulo'])
                self.assertEqual(entities[0].get('name'), shown, f'{page}: título publicado distinto de {shown!r}')
                if shown != book['titulo']:
                    self.assertEqual(entities[0].get('alternateName'), book['titulo'], f'{page}: falta el título original')
                count += 1
        self.assertGreater(count, 0, 'No se revisaron fichas publicadas')

if __name__ == '__main__':
    unittest.main()
