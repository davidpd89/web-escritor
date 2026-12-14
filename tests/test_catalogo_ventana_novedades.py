"""La ventana de novedades es una sola: descubrir (listados por fecha), resolver y priorizar miran el mismo tramo.

Hasta el 14/12 los listados por fecha de todostuslibros iban a hoy+30 mientras la resolución y el orden
llegaban a hoy+183: lo anunciado a más de un mes no entraba nunca como semilla y solo lo traían los sellos.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalogo_amazon as ca  # noqa: E402


class VentanaNovedades(unittest.TestCase):
    def test_config_de_listados_cubre_la_ventana(self):
        cfg = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
        dated = cfg['amazon_catalogo'].get('semillas_fechas', {})
        self.assertGreaterEqual(dated.get('adelante', ca.FRESH_AHEAD), ca.FRESH_AHEAD)
        self.assertGreaterEqual(dated.get('atras', ca.FRESH_BACK), ca.FRESH_BACK)

    def test_sin_ventanas_escritas_a_mano(self):
        """Toda ventana de días del módulo sale de FRESH_BACK/FRESH_AHEAD: un 183 o 60 suelto vuelve a separarlas."""
        source = (ROOT / 'scripts/catalogo_amazon.py').read_text(encoding='utf-8')
        self.assertNotIn('timedelta(days=183)', source)
        self.assertNotIn('timedelta(days=60)', source)
        self.assertNotIn('ahead=183', source)

    def test_autores_de_novedades_usa_la_ventana(self):
        books = [{'fecha_publicacion': '2027-05-01', 'autores': ['Ana Lejos']},
                 {'fecha_publicacion': '2027-08-01', 'autores': ['Fuera Deventana']}]
        names = [a['nombre'] for a in ca.autores_de_novedades(books, [], '2026-12-14')]
        self.assertEqual(names, ['Ana Lejos'])


if __name__ == '__main__':
    unittest.main()
