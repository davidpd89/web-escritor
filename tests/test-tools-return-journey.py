import json
import pathlib
import unittest
import os as _he_os, sys as _he_sys
_he_sys.path.insert(0, _he_os.path.join(_he_os.path.dirname(_he_os.path.abspath(__file__)), '..', 'scripts'))
from html_eventos import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)

ROOT = pathlib.Path(__file__).resolve().parents[1]

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == 'a':
            self.links.append(dict(attrs).get('href', ''))

class ReturnJourney(unittest.TestCase):
    def test_return_to_hub(self):
        registry = json.loads((ROOT / 'data/tools-hub.json').read_text(encoding='utf-8'))
        tools = registry['tools']
        self.assertGreaterEqual(len(tools), 15)
        for tool in tools:
            with self.subTest(tool=tool['slug']):
                path = ROOT / tool['href'].lstrip('/') / 'index.html'
                self.assertTrue(path.is_file())
                parser = LinkParser()
                parser.feed(path.read_text(encoding='utf-8'))
                self.assertIn('/herramientas/', parser.links)

if __name__ == '__main__':
    unittest.main()