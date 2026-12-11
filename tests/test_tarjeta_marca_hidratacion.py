"""El JS del catálogo corta las tarjetas del HTML por una marca literal: la tarjeta de libro tiene que empezar así."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MarcaDeTarjetaTest(unittest.TestCase):
    def test_book_card_starts_with_the_mark_the_js_splits_on(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        marca = re.search(r"const MARK = '([^']+)'", js).group(1)
        self.assertEqual(marca, '<li class="catalogue-card" data-catalogue-book')
        # El builder pone data-catalogue-book a continuación de la clase (dentro de {attrs}); lo que se añada va después.
        builder = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("attrs = f'data-catalogue-book data-group=", builder)
        self.assertIn('<li class="catalogue-card" {attrs} data-card="libro">', builder)


if __name__ == '__main__':
    unittest.main()
