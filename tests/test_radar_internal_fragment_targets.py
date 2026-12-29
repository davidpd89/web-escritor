import sys
import unittest
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path
from urllib.parse import urlsplit, unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from panel_catalogo import ID_CASILLA  # noqa: E402

PAGE = Path(__file__).resolve().parents[1] / 'convocatorias-escritores/index.html'


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.add(a['id'])
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])


class FragmentTargets(unittest.TestCase):
    def test_local_fragments_resolve(self):
        doc = Document()
        doc.feed(PAGE.read_text(encoding='utf-8'))
        checked = 0
        for href in doc.links:
            u = urlsplit(href)
            if not u.fragment:
                continue
            if u.scheme or u.netloc:
                continue
            if u.path not in ('', '.', '/convocatorias-escritores/', '/convocatorias-escritores/index.html'):
                continue
            target = unquote(u.fragment)
            if target.startswith('estado='):
                continue  # vista del catálogo («Incluir cerrados»), no un ancla
            if '=' in target:  # un filtro: lo lee el JS y tiene que haber casilla que marcar
                target = ID_CASILLA + target
            self.assertIn(target, doc.ids, f'/convocatorias-escritores/: ancla inexistente {href}')
            checked += 1
        self.assertGreater(checked, 0, '/convocatorias-escritores/: no se comprobaron anclas locales')


if __name__ == '__main__':
    unittest.main()
