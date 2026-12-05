import importlib.util
import json
import re
import unittest
import os as _he_os, sys as _he_sys
_he_sys.path.insert(0, _he_os.path.join(_he_os.path.dirname(_he_os.path.abspath(__file__)), '..', 'scripts'))
from html_eventos import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('pagefind_media_preservation', ROOT / 'scripts/build-pagefind-index.py')
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)
MEDIA = {'img', 'picture', 'source', 'video', 'audio', 'track'}

class MediaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag in MEDIA:
            self.items.append(('start', tag, tuple(attrs)))

    def handle_startendtag(self, tag, attrs):
        if tag in MEDIA:
            self.items.append(('empty', tag, tuple(attrs)))

    def handle_endtag(self, tag):
        if tag in MEDIA:
            self.items.append(('end', tag))

def media(text):
    parser = MediaParser()
    parser.feed(text)
    return parser.items

class PagefindMediaPreservation(unittest.TestCase):
    def test_registry_title_injection_preserves_media(self):
        registry = json.loads((ROOT / 'data/content-registry.json').read_text(encoding='utf-8'))
        # Primera entrada con etiqueta por página, indexada una vez: buscarla en la lista por cada página era
        # cuadrático (18.700 x 18.700) y se llevaba ~7 min de la puerta (05/12).
        first = {}
        for entry in registry['entries']:
            if entry.get('label'):
                first.setdefault(entry.get('sourceFile'), entry)
        checked = parsed = 0
        for rel in BUILDER.eligible_pages(ROOT):
            entry = first.get(rel)
            if entry is None:
                continue
            original = (ROOT / rel).read_text(encoding='utf-8')
            transformed = BUILDER.inject_registry_search_title(original, entry)
            # Toda página: lo único que cambia es un trozo insertado en el primer </head>, y ese trozo es una sola
            # etiqueta sin multimedia. Parsear las 18.700 páginas enteras dos veces se llevaba ~6 min (05/12).
            head = re.search(r'</head\s*>', original, re.I)
            if head is None:
                self.assertEqual(transformed, original, rel)
                continue
            i, delta = head.start(), len(transformed) - len(original)
            inserted = transformed[i:i + delta]
            self.assertEqual(transformed[:i] + transformed[i + delta:], original, f'{rel}: cambia algo más que la inserción')
            self.assertEqual(inserted.count('<'), 1, f'{rel}: la inserción abre más de una etiqueta: {inserted!r}')
            self.assertEqual(media(inserted), [], f'{rel}: la inserción añade multimedia')
            # Comparación completa con el parser en una muestra fija y en las etiquetas con caracteres especiales.
            if checked % 50 == 0 or set(entry['label']) & set('<>&"\''):
                self.assertEqual(media(original), media(transformed), f'{rel}: Pagefind altera elementos o atributos multimedia')
                parsed += 1
            checked += 1
        self.assertGreater(parsed, 0, 'No se comparó ninguna página con el parser')
        self.assertGreater(checked, 0, 'No se verificaron páginas indexables con etiqueta editorial')

if __name__ == '__main__':
    unittest.main()
