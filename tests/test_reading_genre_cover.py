"""Portada de cada tarjeta de «Géneros del catálogo» (P10-3, David 17/12): el libro publicado que más vende en
Amazon.es, sin repetir libro entre géneros; sin puestos de venta, el más reciente, como antes."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('catalogue_builder_genre_cover', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

ANCHOR = '2026-12-18'


def book(i, fecha):
    return {'id': f'isbn-{i}', 'fecha_publicacion': fecha, 'titulo': f'Libro {i}', 'autores': ['Autora'], 'edicion': 'Tapa blanda'}


def hub(cid, books):
    return ({'id': cid, 'nombre': cid}, books)


class GenreCoverTest(unittest.TestCase):
    def test_best_seller_wins_over_newest_and_is_not_repeated(self):
        a, b, c = book(1, '2026-12-17'), book(2, '2020-01-01'), book(3, '2025-06-01')
        hubs = [hub('fantasia', [a, b, c]), hub('romance', [b, c])]
        chosen = builder.genre_cover_books(hubs, ANCHOR, {'isbn-2': 3, 'isbn-3': 40})
        self.assertEqual(chosen['fantasia']['id'], 'isbn-2')
        self.assertEqual(chosen['romance']['id'], 'isbn-3', 'el más vendido ya se usó en otro género')

    def test_without_ranks_falls_back_to_newest_released(self):
        upcoming, new, old = book(1, '2027-02-01'), book(2, '2026-12-10'), book(3, '2024-01-01')
        chosen = builder.genre_cover_books([hub('ensayo', [upcoming, new, old])], ANCHOR, {'isbn-1': 1})
        self.assertEqual(chosen['ensayo']['id'], 'isbn-2', 'un libro aún no publicado no es portada')

    def test_genre_with_a_single_already_used_book_keeps_a_cover(self):
        only = book(1, '2025-01-01')
        chosen = builder.genre_cover_books([hub('a', [only]), hub('b', [only])], ANCHOR, {})
        self.assertEqual(chosen['b']['id'], 'isbn-1')

    def test_sales_positions_keep_the_best_and_skip_junk(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'assets').mkdir()
            (Path(tmp) / 'assets/reading-market.json').write_text(json.dumps({'schema_version': 1, 'sales_ranks': [
                {'libro_id': 'isbn-1', 'posicion': 9}, {'libro_id': 'isbn-1', 'posicion': 4},
                {'libro_id': 'isbn-2', 'posicion': 0}, {'libro_id': 'isbn-3', 'posicion': '7'}, 'basura']}), encoding='utf-8')
            self.assertEqual(builder.amazon_sales_positions(Path(tmp)), {'isbn-1': 4})
            self.assertEqual(builder.amazon_sales_positions(Path(tmp) / 'no-existe'), {})


if __name__ == '__main__':
    unittest.main()
