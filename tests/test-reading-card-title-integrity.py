import importlib.util
import json
import re
import unittest
import os as _he_os, sys as _he_sys
_he_sys.path.insert(0, _he_os.path.join(_he_os.path.dirname(_he_os.path.abspath(__file__)), '..', 'scripts'))
from html_eventos import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reading_title_builder", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

class CardParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.depth = 0
        self.heading = 0
        self.parts = []
        self.href = None
        self.book_id = None
        self.label = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.depth:
            if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}:
                self.depth += 1
            if tag == 'h3':
                self.heading = self.depth
            if self.heading and tag == 'a':
                self.href = attrs.get('href')
                self.label = attrs.get('aria-label', '')
        elif 'data-catalogue-book' in attrs:
            self.depth = 1
            self.book_id = attrs.get('data-book-id')
            self.heading = 0
            self.parts = []
            self.href = None
            self.label = ""

    def handle_endtag(self, tag):
        if self.depth:
            if self.depth == self.heading:
                self.heading = 0
            self.depth -= 1
            if not self.depth:
                self.cards.append((self.book_id, ''.join(self.parts).strip(), self.label))

    def handle_data(self, data):
        if self.heading:
            self.parts.append(data)

class CardTitleIntegrityTest(unittest.TestCase):
    def test_long_titles_are_not_shortened(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        html = ''.join(page.read_text(encoding='utf-8') for page in [ROOT / 'recomendaciones/index.html', *ROOT.glob('recomendaciones/pagina/*/index.html')])
        parser = CardParser()
        parser.feed(html)
        # La tarjeta se identifica por su id: el título puede enlazar a Amazon o a la ficha según haya oferta.
        cards = {book_id: (title, label) for book_id, title, label in parser.cards}
        books = [b for b in data['libros'] if b['estado'] == 'publicado']
        selected = [b for b in books if len(b['titulo']) >= 45 or re.search(r'[¿?():]', b['titulo'])]
        self.assertTrue(selected, 'No se encontraron títulos largos o con puntuación editorial')
        for book in selected:
            with self.subTest(book=book['id']):
                full = book['titulo'].strip()
                title, label = cards[book['id']]
                # Contrato de tarjeta (docs/contrato-tarjeta-libro.md): dos líneas visibles y el título entero en aria-label.
                self.assertEqual(title, builder.card_title(book), f'título de tarjeta alterado: {full!r}')
                self.assertTrue(full.startswith(title.rstrip('…').rstrip()), f'la tarjeta no empieza por el título: {title!r}')
                self.assertIn(full, label, f'aria-label sin el título completo: {full!r}')

if __name__ == '__main__':
    unittest.main()
