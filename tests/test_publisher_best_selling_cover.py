"""La imagen de un sello es la portada de su libro más vendido, no la del último que publicó (David, 22/12).

Datos sintéticos en un directorio temporal; no lee la carga ni hace peticiones.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('publisher_best_selling_cover', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class BestSelling(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        (root / 'assets').mkdir()
        (root / 'assets/reading-market.json').write_text(json.dumps({'schema_version': 1, 'offers': [], 'ratings': [
            {'libro_id': 'nuevo', 'puntuacion': 4.0, 'numero_valoraciones': 3, 'fuente': 'amazon', 'actualizado_en': '2026-12-20T00:00:00Z'},
            {'libro_id': 'popular', 'puntuacion': 4.5, 'numero_valoraciones': 900, 'fuente': 'amazon', 'actualizado_en': '2026-12-20T00:00:00Z'},
        ], 'sales_ranks': [
            {'libro_id': 'ventas', 'posicion': 40, 'fuente': 'amazon_es_books', 'actualizado_en': '2026-12-01T00:00:00Z'},
            {'libro_id': 'ventas', 'posicion': 900, 'fuente': 'amazon_es_books', 'actualizado_en': '2026-12-20T00:00:00Z'},
            {'libro_id': 'ficha', 'posicion': 0, 'fuente': 'amazon_es_books', 'actualizado_en': '2026-12-20T00:00:00Z'},
        ]}), encoding='utf-8')
        self._orig = (m.amazon_ratings, m.amazon_sales_ranks)
        m.amazon_ratings = lambda root_=None: self._orig[0](root)
        m.amazon_sales_ranks = lambda root_=None: self._orig[1](root)

    def tearDown(self):
        m.amazon_ratings, m.amazon_sales_ranks = self._orig
        m.amazon_ratings.cache_clear()
        m.amazon_sales_ranks.cache_clear()
        m.market_payload.cache_clear()
        self._tmp.cleanup()

    def test_el_puesto_en_libros_manda_y_vale_el_ultimo_leido(self):
        bs = [{'id': 'nuevo'}, {'id': 'popular'}, {'id': 'ventas'}]
        self.assertEqual(m.best_selling(bs)['id'], 'ventas')

    def test_el_puesto_de_la_ficha_cuenta_y_gana_al_mas_bajo(self):
        bs = [{'id': 'ventas'}, {'id': 'ficha', 'mas_vendidos_amazon': {'fecha': '2026-12-20', 'puestos': [
            {'puesto': 2, 'categoria': 'Novela negra'}, {'puesto': 120, 'categoria': 'Libros'}]}}]
        self.assertEqual(m.best_selling(bs)['id'], 'ficha')

    def test_sin_puestos_las_valoraciones_y_luego_el_orden(self):
        self.assertEqual(m.best_selling([{'id': 'nuevo'}, {'id': 'popular'}])['id'], 'popular')
        self.assertEqual(m.best_selling([{'id': 'x'}, {'id': 'y'}])['id'], 'x')
        self.assertIsNone(m.best_selling([]))


if __name__ == '__main__':
    unittest.main()
