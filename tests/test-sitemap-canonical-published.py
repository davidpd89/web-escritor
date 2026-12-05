import unittest
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)
from urllib.parse import urlsplit
import os as _he_os, sys as _he_sys
_he_sys.path.insert(0, _he_os.path.join(_he_os.path.dirname(_he_os.path.abspath(__file__)), '..', 'scripts'))
from html_eventos import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'https://davidportodiaz.com'

class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
    def handle_starttag(self, tag, attrs):
        if tag != 'link':
            return
        a = dict(attrs)
        if 'canonical' in a.get('rel', '').lower().split():
            self.canonicals.append(a.get('href', ''))

def normalize(url):
    p = urlsplit(url)
    path = p.path.rstrip('/') or '/'
    return p.scheme.lower(), p.netloc.lower(), path

class TestSitemapCanonical(unittest.TestCase):
    def test_published_canonicals(self):
        urls = sitemap_urls.locs(ROOT)
        self.assertTrue(urls, 'sitemap.xml: no contiene URLs')
        for url in urls:
            with self.subTest(url=url):
                parsed = urlsplit(url)
                self.assertEqual(parsed.netloc, urlsplit(DOMAIN).netloc, url)
                path = parsed.path
                file = ROOT / (path.lstrip('/') + 'index.html' if path.endswith('/') else path.lstrip('/'))
                self.assertTrue(file.is_file(), f'{url}: HTML publicado inexistente: {file}')
                parser = Metadata()
                parser.feed(file.read_text(encoding='utf-8'))
                self.assertEqual(len(parser.canonicals), 1, f'{url}: canonical ausente o duplicado: {parser.canonicals}')
                self.assertEqual(normalize(parser.canonicals[0]), normalize(url), f'{url}: canonical divergente: {parser.canonicals[0]}')

if __name__ == '__main__':
    unittest.main()