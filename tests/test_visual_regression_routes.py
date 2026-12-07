"""Contrato del manifiesto de la regresión visual (CI-032, 06/12/2026).

qa/visual-regression-routes.json es la única fuente de rutas, viewports e ids de baseline: la leen
qa/visual-regression-browser.mjs y scripts/ci_plan.py. Este contrato impide que vuelvan a divergir.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFIESTO = ROOT / 'qa' / 'visual-regression-routes.json'
BASELINES = ROOT / 'qa' / 'visual-baselines'
MJS = ROOT / 'qa' / 'visual-regression-browser.mjs'


class ManifiestoVisualTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datos = json.loads(MANIFIESTO.read_text(encoding='utf-8'))
        cls.rutas = cls.datos['routes']
        cls.viewports = cls.datos['viewports']

    def test_ids_y_rutas_unicos_y_bien_formados(self):
        ids = [r['id'] for r in self.rutas]
        rutas = [r['route'] for r in self.rutas]
        self.assertTrue(rutas)
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertEqual(len(rutas), len(set(rutas)), rutas)
        for r in self.rutas:
            self.assertRegex(r['id'], r'^[a-z0-9-]+$')
            self.assertTrue(r['route'].startswith('/'), r)
            self.assertIsInstance(r.get('soft', False), bool, r)
            self.assertLessEqual(set(r), {'id', 'route', 'soft'}, r)

    def test_viewports_validos(self):
        nombres = [v['name'] for v in self.viewports]
        self.assertTrue(nombres)
        self.assertEqual(len(nombres), len(set(nombres)))
        for v in self.viewports:
            self.assertIsInstance(v['width'], int)
            self.assertIsInstance(v['height'], int)

    def test_cada_ruta_y_viewport_tiene_baseline_y_no_hay_huerfanas(self):
        esperadas = {f"{r['id']}__{v['name']}.png" for r in self.rutas for v in self.viewports}
        presentes = {p.name for p in BASELINES.glob('*.png')}
        self.assertEqual(sorted(esperadas - presentes), [], 'rutas sin baseline')
        self.assertEqual(sorted(presentes - esperadas), [], 'baselines huérfanas')

    def test_el_mjs_no_tiene_rutas_literales(self):
        texto = MJS.read_text(encoding='utf-8')
        self.assertIn('visual-regression-routes.json', texto)
        for literal in ('const ROUTES = [', 'const VIEWPORTS = [', 'const SOFT_GATED_ROUTES = new Set(['):
            self.assertNotIn(literal, texto)
        self.assertIsNone(re.search(r"['\"]/[a-z0-9-]+/['\"]", texto), 'ruta literal en el .mjs')


if __name__ == '__main__':
    unittest.main()
