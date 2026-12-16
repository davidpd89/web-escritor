"""Fechas en español en las fichas de editoriales (ronda 88): historial y meta descripción.

Fallo: /editoriales/uzanza-editorial/ mostraba «2026-10-04 — Verificado en la página oficial…» en el historial y el
snippet de búsqueda decía «comprobado el 2026-10-04». El `datetime=` sigue ISO; el texto que lee la persona, no.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('build_editoriales_fechas', ROOT / 'scripts' / 'build-editoriales.py')
BE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BE)

ISO_VISIBLE = re.compile(r'(?<![\w/"=-])\d{4}-\d{2}-\d{2}(?![\w/-])')


def registro():
    return {
        'name': 'Editorial Prueba', 'slug': 'editorial-prueba', 'status': 'closed', 'verified_at': '2026-10-04',
        'submission_channel': 'Formulario', 'submission_url': 'https://example.org/envios', 'sources': [],
        'history': [
            {'date': '2026-09-01', 'event': 'Primera comprobación.', 'source_url': 'https://example.org/a'},
            {'date': '2026-10-04', 'event': 'Verificado en la página oficial.', 'source_url': 'https://example.org/b'},
        ],
    }


class FechasEnEspanolTests(unittest.TestCase):
    def test_fecha_larga(self):
        self.assertEqual(BE.fecha_larga_es('2026-10-04'), '4 de octubre de 2026')
        self.assertEqual(BE.fecha_larga_es('2027-02-28'), '28 de febrero de 2027')
        self.assertEqual(BE.fecha_larga_es('2026-13-01'), '2026-13-01')  # no inventa un mes
        self.assertEqual(BE.fecha_larga_es(''), '')

    def test_historial_en_castellano_y_datetime_iso(self):
        html = BE.render_history(registro())
        self.assertIn('<time datetime="2026-10-04">4 de octubre de 2026</time>', html)
        self.assertIn('<time datetime="2026-09-01">1 de septiembre de 2026</time>', html)
        self.assertLess(html.index('4 de octubre'), html.index('1 de septiembre'), 'el más reciente primero')
        self.assertIsNone(ISO_VISIBLE.search(re.sub(r'datetime="[^"]*"', '', html)), 'ISO crudo a la vista')

    def test_meta_descripcion_sin_iso(self):
        texto = BE.detail_description(registro())
        self.assertIn('comprobado el 4 de octubre de 2026', texto)
        self.assertIsNone(ISO_VISIBLE.search(texto), texto)


if __name__ == '__main__':
    unittest.main()
