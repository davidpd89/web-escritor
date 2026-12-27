import json
import unittest
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import portada_provisional  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

class Schemas(HTMLParser):
    SOLO = ('script',)

    def __init__(self):
        super().__init__()
        self.capture = False
        self.parts = []
        self.entities = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self.capture = True
            self.parts = []

    def handle_data(self, text):
        if self.capture:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if tag == 'script' and self.capture:
            document = json.loads(''.join(self.parts))
            self.entities.extend(document.get('@graph', [document]))
            self.capture = False

class ModifiedDateParity(unittest.TestCase):
    def test_dates_match_published_pages(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        checked = 0
        for book in data['libros']:
            if not portada_provisional.en_la_web(book):  # solo lo que tiene ficha (sin provisionales ni autopublicados)
                continue
            page = ROOT / 'recomendaciones/libros' / book['slug'] / 'index.html'
            with self.subTest(page=str(page)):
                self.assertTrue(page.is_file(), f"{book['id']} {page}: falta HTML")
                parser = Schemas()
                try:
                    parser.feed(page.read_text(encoding='utf-8'))
                except json.JSONDecodeError as error:
                    self.fail(f"{book['id']} {page}: JSON-LD no válido: {error}")
                pages = [e for e in parser.entities if isinstance(e, dict) and e.get('@type') == 'WebPage']
                self.assertEqual(len(pages), 1, f"{book['id']} {page}: WebPage ausente o duplicado")
                expected = book['fecha_actualizacion']
                self.assertEqual(pages[0].get('dateModified'), expected, f"{book['id']} {page}: dateModified no coincide con {expected}")
                checked += 1
        self.assertGreater(checked, 0, 'No se comprobaron fechas')

if __name__ == '__main__':
    unittest.main()
