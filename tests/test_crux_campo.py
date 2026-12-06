"""crux_campo.py: tabla de Core Web Vitals de campo; 404 = sin datos, 403 = avisa sin fallar (05/12)."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import crux_campo as crux  # noqa: E402

REGISTRO = {'record': {'metrics': {
    'largest_contentful_paint': {'percentiles': {'p75': 4600}},
    'interaction_to_next_paint': {'percentiles': {'p75': 120}},
    'cumulative_layout_shift': {'percentiles': {'p75': '0.05'}},
}}}


def falsa(clave, cuerpo):
    if cuerpo.get('url', '').endswith('/editoriales/'):
        raise HTTPError('u', 404, 'no', {}, io.BytesIO(b'{}'))
    return REGISTRO


class CruxTest(unittest.TestCase):
    def test_categorias_por_umbral(self):
        self.assertEqual(crux.categoria('LCP', 2500), 'buena')
        self.assertEqual(crux.categoria('LCP', 3000), 'mejorable')
        self.assertEqual(crux.categoria('CLS', 0.3), 'mala')
        self.assertEqual(crux.categoria('INP', None), '—')

    def test_informe_marca_sin_datos_y_zona_mala(self):
        with mock.patch.object(crux, 'consultar', falsa):
            filas = crux.medir('k', [('origen', {'origin': 'x'}), ('/editoriales/', {'url': 'x/editoriales/'})])
        texto = crux.informe(filas)
        self.assertIn('sin tráfico suficiente', texto)
        self.assertIn('4600 ms (mala)', texto)
        self.assertIn('0.05 (buena)', texto)
        self.assertIn('origen PHONE LCP', texto)
        self.assertEqual(filas[0]['valores']['TTFB'], None)

    def test_403_avisa_y_sale_con_0(self):
        def prohibido(clave, cuerpo):
            raise HTTPError('u', 403, 'no', {}, io.BytesIO(b'{"reason": "SERVICE_DISABLED"}'))
        salida = io.StringIO()
        with mock.patch.dict('os.environ', {'CRUX_API_KEY': 'k', 'GITHUB_STEP_SUMMARY': ''}), \
                mock.patch.object(crux, 'consultar', prohibido), mock.patch('sys.stdout', salida):
            self.assertEqual(crux.main([]), 0)
        self.assertIn('chromeuxreport.googleapis.com', salida.getvalue())

    def test_403_por_restriccion_de_la_clave_dice_donde_tocar(self):
        """05/12: la API estaba habilitada pero la clave restringida a otras: el aviso mandaba a habilitarla."""
        cuerpo = '{"status": "PERMISSION_DENIED", "reason": "ACCESS_DENIED"}'
        self.assertIn('Restricciones de API', crux.motivo_403(cuerpo))
        self.assertIn('apis/library', crux.motivo_403('PERMISSION_DENIED SERVICE_DISABLED'))

    def test_sin_clave_no_falla(self):
        with mock.patch.dict('os.environ', {'CRUX_API_KEY': '', 'GITHUB_STEP_SUMMARY': ''}), \
                mock.patch('sys.stdout', io.StringIO()):
            self.assertEqual(crux.main([]), 0)

    def test_salida_json(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict('os.environ', {'CRUX_API_KEY': 'k', 'GITHUB_STEP_SUMMARY': ''}), \
                mock.patch.object(crux, 'consultar', falsa), mock.patch('sys.stdout', io.StringIO()), \
                mock.patch('pathlib.Path.cwd', return_value=Path(tmp)):
            self.assertEqual(crux.main(['--salida', str(Path(tmp, 'c.json'))]), 0)
            datos = json.loads(Path(tmp, 'c.json').read_text(encoding='utf-8'))
        self.assertEqual(len(datos), 2 * (1 + len(crux.FIJAS)))


if __name__ == '__main__':
    unittest.main()
