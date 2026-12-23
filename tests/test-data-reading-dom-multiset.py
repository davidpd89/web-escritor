from __future__ import annotations
from collections import Counter
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
import reading_catalogue_store as catalogue_store  # noqa: E402
from portada_provisional import en_la_web  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
raw = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
# Sin portada real el libro sigue publicado en data/ pero no sale en la web (#2703).
expected = Counter(book['id'] for book in raw['libros'] if en_la_web(book))

class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'data-catalogue-book' in a:
            assert tag == 'li', f'Tarjeta con elemento inesperado: {tag}'
            assert a.get('data-book-id'), 'Tarjeta sin ID'
            self.ids.append(a['data-book-id'])

parser = Cards()
for page in [ROOT / 'recomendaciones/index.html', *ROOT.glob('recomendaciones/pagina/*/index.html')]:
    parser.feed(page.read_text(encoding='utf-8'))
actual = Counter(parser.ids)
missing = expected - actual
extra = actual - expected
assert not missing, f'Libros publicados sin tarjeta: {missing}'
assert not extra, f'Tarjetas extra o duplicadas: {extra}'
assert expected, 'Catálogo publicado vacío'
print(f'OK: {sum(expected.values())} libros y tarjetas sin divergencias')
