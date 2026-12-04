import json
from collections import Counter
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def priced():
    """Amazon prices now live per format in the catalogue (formatos_compra)."""
    catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    return [(book, option) for book in catalogue['libros']
            for option in book.get('formatos_compra', []) if 'precio_centimos' in option]


class MarketFormatUniqueness(unittest.TestCase):
    def test_one_price_per_book_and_format(self):
        catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        self.assertTrue(priced(), 'reading-catalogue.json: no hay formatos con precio que comprobar')
        for book in catalogue['libros']:
            counts = Counter(o['formato'] for o in book.get('formatos_compra', []))
            for fmt, n in counts.items():
                self.assertEqual(n, 1, f'{book["id"]}, formato {fmt}: {n} entradas contradictorias')

if __name__ == '__main__':
    unittest.main()
