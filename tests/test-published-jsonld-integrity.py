import json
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

class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.blocks = []
    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type', '').lower() == 'application/ld+json':
            self.active = True
            self.blocks.append('')
    def handle_data(self, data):
        if self.active:
            self.blocks[-1] += data
    def handle_endtag(self, tag):
        if tag == 'script':
            self.active = False

def nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from nodes(item)
    elif isinstance(value, dict):
        yield value
        if '@graph' in value:
            yield from nodes(value['@graph'])

class TestJsonLd(unittest.TestCase):
    def test_jsonld_on_published_pages(self):
        urls = sitemap_urls.locs(ROOT)
        checked = 0
        for url in urls:
            path = urlsplit(url).path
            file = ROOT / (path.lstrip('/') + 'index.html' if path.endswith('/') else path.lstrip('/'))
            if not file.is_file():
                continue
            parser = Scripts()
            parser.feed(file.read_text(encoding='utf-8'))
            for number, block in enumerate(parser.blocks, 1):
                with self.subTest(url=url, block=number):
                    value = json.loads(block)
                    self.assertIsInstance(value, (dict, list), f'{url}: JSON-LD raíz inválida')
                    objects = list(nodes(value))
                    self.assertTrue(objects, f'{url}: JSON-LD vacío')
                    contexts = [x.get('@context') for x in objects if '@context' in x]
                    self.assertTrue(any(isinstance(c, str) and c.rstrip('/') in ('https://schema.org', 'http://schema.org') for c in contexts), f'{url}: bloque {number} sin contexto Schema.org')
                    checked += 1
        self.assertGreater(checked, 0, 'Ningún JSON-LD publicado fue analizado')

if __name__ == '__main__':
    unittest.main()