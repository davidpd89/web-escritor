"""Tarjeta del catálogo (David, 21/12): estrellas de Amazon con dato vigente, «Más vendido» e insignia de edición.

Datos sintéticos en un directorio temporal; no lee la carga ni hace peticiones.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_card_badges_rating', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def _market(tmp, ratings=(), ranks=()):
    (tmp / 'assets').mkdir(parents=True, exist_ok=True)
    (tmp / 'assets/reading-market.json').write_text(
        json.dumps({'schema_version': 1, 'offers': [], 'ratings': list(ratings), 'sales_ranks': list(ranks)}), encoding='utf-8')


class RatingLine(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _market(self.root, ratings=[
            {'libro_id': 'a', 'puntuacion': 4.2, 'numero_valoraciones': 10, 'fuente': 'amazon', 'actualizado_en': '2026-12-01T00:00:00Z'},
            {'libro_id': 'a', 'puntuacion': 4.6, 'numero_valoraciones': 1497, 'fuente': 'amazon', 'actualizado_en': '2026-12-20T00:00:00Z'},
            {'libro_id': 'g', 'puntuacion': 4.9, 'numero_valoraciones': 50, 'fuente': 'goodreads', 'actualizado_en': '2026-12-20T00:00:00Z'},
            {'libro_id': 'z', 'puntuacion': 0, 'numero_valoraciones': 0, 'fuente': 'amazon', 'actualizado_en': '2026-12-20T00:00:00Z'},
        ])
        self._orig = m.amazon_ratings_dated
        m.amazon_ratings_dated = lambda root=None: self._orig(self.root)
        self._hoy, m.HOY = m.HOY, '2026-12-23'

    def tearDown(self):
        m.amazon_ratings_dated = self._orig
        m.HOY = self._hoy
        m.amazon_ratings_dated.cache_clear()
        m.market_payload.cache_clear()
        self._tmp.cleanup()

    def test_latest_amazon_rating_without_store_text(self):
        html = m.stars_line({'id': 'a'})
        self.assertIn('4,6 (1.497 valoraciones)', html)
        self.assertIn('data-half="9"', html)
        self.assertIn('dato del 20/12/2026', html)  # el lector de pantalla oye el día del dato
        self.assertNotIn('Amazon', html)
        self.assertNotIn('style=', html)  # CSP sin 'unsafe-inline'

    def test_no_line_without_current_rating(self):
        # D4, tarea 9: sin nota vigente la tarjeta queda como hoy, sin hueco ni «0 (0)».
        for book_id in ('g', 'z', 'sin-datos'):  # Goodreads no cuenta; 0 valoraciones no es nota
            self.assertEqual(m.stars_line({'id': book_id}), '')


class Bestseller(unittest.TestCase):
    def test_top_recent_amazon_ranks_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            _market(root, ranks=[
                {'libro_id': 'top', 'posicion': 3, 'fuente': 'amazon_es_books', 'actualizado_en': '2026-12-20T08:00:00Z'},
                {'libro_id': 'lejos', 'posicion': 101, 'fuente': 'amazon_es_books', 'actualizado_en': '2026-12-20T08:00:00Z'},
                {'libro_id': 'viejo', 'posicion': 1, 'fuente': 'amazon_es_books', 'actualizado_en': '2026-12-01T08:00:00Z'},
                {'libro_id': 'otra', 'posicion': 1, 'fuente': 'otra_tienda', 'actualizado_en': '2026-12-20T08:00:00Z'},
            ])
            try:
                self.assertEqual(m.bestseller_ids('2026-12-21', root), frozenset({'top'}))
            finally:
                m.bestseller_ids.cache_clear()
                m.market_payload.cache_clear()

    def test_badge_text_has_no_number(self):
        orig = m.bestseller_ids
        m.bestseller_ids = lambda today, root=None: frozenset({'top'})
        try:
            self.assertEqual(m.bestseller_badge({'id': 'top'}),
                             '<span class="catalogue-badge catalogue-badge--bestseller">Más vendido</span>')
            self.assertEqual(m.bestseller_badge({'id': 'otro'}), '')
        finally:
            m.bestseller_ids = orig

    def test_numero_uno_de_un_departamento_reciente(self):
        uno = {'fecha': '2026-12-20', 'puestos': [{'puesto': 1, 'categoria': 'Novela negra'}]}
        self.assertTrue(m.numero_uno_reciente({'mas_vendidos_amazon': uno}, '2026-12-21'))
        self.assertFalse(m.numero_uno_reciente({'mas_vendidos_amazon': {**uno, 'fecha': '2026-12-01'}}, '2026-12-21'))
        self.assertFalse(m.numero_uno_reciente({'mas_vendidos_amazon': {**uno, 'puestos': [{'puesto': 2, 'categoria': 'X'}]}},
                                               '2026-12-21'))
        self.assertFalse(m.numero_uno_reciente({}, '2026-12-21'))


class EditionBadge(unittest.TestCase):
    def test_labels(self):
        cases = {
            'Orgullo y prejuicio. Edición ilustrada': 'Edición ilustrada',
            'Dune (Edición coleccionista)': 'Edición coleccionista',
            'El Hobbit: edición limitada': 'Edición limitada',
            'Cien años de soledad. Edición conmemorativa de la RAE': 'Edición especial',
            'Harry Potter. Edición especial 25 aniversario': 'Edición especial',
        }
        for title, label in cases.items():
            self.assertIn(f'>{label}<', m.edition_badge({'titulo': title}), title)

    def test_descriptive_titles_have_no_badge(self):
        for title in ('Atlas de la mitología ilustrado', 'La edición de textos', 'Ilustrada', ''):
            self.assertEqual(m.edition_badge({'titulo': title}), '', title)

    def test_band_comes_from_the_single_detector(self):
        # Decisión de David 23/12: cantos tintados, numeradas o la sinopsis de la editorial también llevan banda.
        cases = {
            'Bajo mi piel: Edición con cantos tintados (Ficción)': ('Edición especial', ''),
            'Cartas de Ciudad Reloj - Edición Numerada': ('Edición limitada', ''),
            'Dragonborn. El amanecer de los dragones': ('Edición especial', 'Ahora en una edición de lujo con cantos tintados.'),
        }
        for title, (label, synopsis) in cases.items():
            html = m.edition_badge({'titulo': title, 'sinopsis_completa': synopsis})
            self.assertIn(f'>{label}<', html, title)
            self.assertIn('catalogue-badge--edition', html)
            self.assertIn('data-edicion-especial', html)

    def test_band_is_not_the_novelty_ribbon(self):
        html = m.edition_badge({'titulo': 'Dune (Edición coleccionista)'})
        self.assertNotIn('catalogue-novelty', html)
        self.assertNotIn('Novedad', html)
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        self.assertIn('.catalogue-badge--edition{bottom:6px;left:6px;', css)


if __name__ == '__main__':
    unittest.main()
