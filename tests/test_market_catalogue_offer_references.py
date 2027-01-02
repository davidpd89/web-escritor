import json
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


class MarketCatalogueReferences(unittest.TestCase):
    def test_prices_belong_to_published_books(self):
        market = json.loads((ROOT / 'assets/reading-market.json').read_text(encoding='utf-8'))
        self.assertEqual(market['offers'], [], 'reading-market.json: los precios se guardan en el catálogo')
        self.assertTrue(priced(), 'reading-catalogue.json: no hay precios publicados')
        for book, option in priced():
            with self.subTest(book=book['id'], format=option['formato']):
                self.assertTrue(book.get('precios_amazon_revision'), f'{book["id"]}: precio sin fecha de revisión')

    def test_un_borrador_con_precio_lo_limpia_la_entrada(self):
        """Una PR retira el libro y otra le pone precio: git junta las dos y queda un borrador con precio
        (isbn-9788497429009 e isbn-9788415821168, 02/01/2027). No se publica; lo limpia la carga y la auditoría."""
        import reading_quarantine
        book = {'id': 'x', 'titulo': 'Cuentos de la selva', 'estado': 'borrador',
                'formatos_compra': [{'formato': 'ebook', 'precio_centimos': 94, 'precio_referencia_centimos': 99}]}
        self.assertIn(reading_quarantine.repair_retire_non_reading, reading_quarantine.REPAIRS)
        reading_quarantine.repair_retire_non_reading([book], ROOT, '2027-01-02')
        self.assertEqual(book['formatos_compra'], [{'formato': 'ebook'}])

if __name__ == '__main__':
    unittest.main()
