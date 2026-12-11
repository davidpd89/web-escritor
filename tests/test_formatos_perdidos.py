"""El informe de formatos perdidos cuenta bien y avisa si el relleno se atasca (11/12/2026)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import formatos_perdidos as f  # noqa: E402
import reading_amazon_market as m  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402


def book(i, searched, formats=('tapa-blanda',), published='2026-06-01'):
    return {'id': f'isbn-{i}', 'estado': 'publicado', 'isbn13': '9788417860790', 'fecha_publicacion': published,
            'formatos_amazon_buscados': searched, 'formatos_compra': [{'formato': x} for x in formats]}


class InformeTests(unittest.TestCase):
    def test_counts_reasons_and_coverage(self):
        books = [book(1, None), book(2, '2026-12-01'), book(3, '2026-12-13', formats=('tapa-blanda', 'ebook')),
                 book(4, '2026-12-13', formats=('ebook', 'audiolibro'))]
        info = f.report(books, date(2026, 12, 14))
        self.assertEqual(info['pendientes_por_motivo'], {'nuevo': 1, 'metodo': 1})
        self.assertEqual((info['publicados'], info['con_ebook'], info['con_audiolibro']), (4, 2, 1))
        self.assertEqual(info['ejemplos']['nuevo'], ['isbn-1'])

    def test_stalled_only_after_the_grace_period(self):
        pending = {'pendientes_por_motivo': {'metodo': 3}}
        self.assertFalse(f.stalled(pending, date(2026, 12, 20)))
        self.assertTrue(f.stalled(pending, m.DISCOVERY_METHOD_DAY.replace(year=2027, month=2, day=15)))
        self.assertFalse(f.stalled({'pendientes_por_motivo': {}}, date(2027, 6, 1)))

    def test_the_real_catalogue_has_no_search_date_in_the_future(self):
        today = date.today()
        books = catalogue_store.load(ROOT / 'data/reading-catalogue.json')['libros']
        future = [b['id'] for b in books if b.get('formatos_amazon_buscados') and b['formatos_amazon_buscados'] > today.isoformat()]
        self.assertEqual(future, [], 'fecha de búsqueda de formatos posterior a hoy')
        self.assertIn('pendientes_por_motivo', f.report(books, today))


if __name__ == '__main__':
    unittest.main()
