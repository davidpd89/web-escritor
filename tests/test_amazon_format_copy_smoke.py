import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_amazon_market import FORMAT_ORDER, asin_from_url

# Los formatos los fija el mercado de Amazon (bolsillo incluido, #2622): la prueba no lleva su propia lista.
FORMATS = set(FORMAT_ORDER)

class AmazonFormatCopySmoke(unittest.TestCase):
    def test_published_purchase_formats_are_distinct_and_recognisable(self):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        checked = 0
        for book in catalogue['libros']:
            if book.get('estado') != 'publicado':
                continue
            formats = book.get('formatos_compra', [])
            if not formats:
                continue
            seen = set()
            for entry in formats:
                checked += 1
                fmt = entry.get('formato')
                context = f"data/reading-catalogue.json libro={book['id']} formato={fmt!r}"
                self.assertIn(fmt, FORMATS, f'{context}: denominación comercial no reconocida')
                self.assertNotIn(fmt, seen, f'{context}: opción comercial duplicada')
                seen.add(fmt)
                url = entry.get('url')
                self.assertIsInstance(url, str, f'{context}: destino ausente')
                self.assertIsNotNone(asin_from_url(url), f'{context}: el formato anunciado no tiene destino Amazon reconocible: {url!r}')
        self.assertGreater(checked, 0, 'data/reading-catalogue.json: no se comprobaron formatos comerciales publicados')

if __name__ == '__main__':
    unittest.main()
