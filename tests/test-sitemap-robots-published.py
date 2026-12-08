import unittest
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)
from urllib.parse import urlsplit
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import rutas_publicas  # noqa: E402  (URL pública <-> fichero, como Workers)

ROOT = Path(__file__).resolve().parents[1]
NS = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}

class RobotsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.directives = []
    def handle_starttag(self, tag, attrs):
        if tag != 'meta':
            return
        a = dict(attrs)
        if a.get('name', '').lower() in ('robots', 'googlebot'):
            self.directives.extend(x.strip().lower() for x in a.get('content', '').split(','))

class TestPublishedRobots(unittest.TestCase):
    def test_sitemap_does_not_announce_noindex(self):
        urls = sitemap_urls.locs(ROOT)
        self.assertTrue(urls, 'sitemap.xml: sin URLs')
        for url in urls:
            with self.subTest(url=url):
                path = urlsplit(url).path
                file = rutas_publicas.fichero_de_ruta(ROOT, path)
                self.assertTrue(file.is_file(), f'{url}: falta HTML')
                parser = RobotsParser()
                parser.feed(file.read_text(encoding='utf-8'))
                self.assertNotIn('noindex', parser.directives, f'{url}: noindex contradice sitemap.xml')
                self.assertNotIn('none', parser.directives, f'{url}: robots none contradice sitemap.xml')

if __name__ == '__main__':
    unittest.main()