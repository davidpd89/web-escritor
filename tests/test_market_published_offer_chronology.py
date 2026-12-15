import json
from datetime import date
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
from reparar_en_origen import precio_incumple  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def priced():
    """Amazon prices now live per format in the catalogue (formatos_compra)."""
    catalogue = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    return [(book, option) for book in catalogue['libros']
            for option in book.get('formatos_compra', []) if 'precio_centimos' in option]


class PublishedOfferChronology(unittest.TestCase):
    def test_price_dates(self):
        # Prices do not expire: they stay until the nightly sweep brings a newer one.
        self.assertTrue(priced(), 'reading-catalogue.json: no hay fechas de precio que comprobar')
        today = date.today()
        for book, option in priced():
            label = f'{book["id"]}/{option["formato"]}'
            with self.subTest(price=label):
                # Mismo detector que el reparador de entrada (scripts/reparar_en_origen.py): lo que se rechaza aquí es
                # exactamente lo que se repara al entrar el dato.
                self.assertIsNone(precio_incumple(book, option, today), f'{label}: {precio_incumple(book, option, today)}')

if __name__ == '__main__':
    unittest.main()
