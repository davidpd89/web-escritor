"""El día del catálogo en CI es el del evento: jobs a ambos lados de la medianoche comparten huella (23/12)."""
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import dia_catalogo_ci as d  # noqa: E402

EVENTO = '2026-12-22T22:58:00Z'  # 23:58 en Madrid


class DiaCatalogoCiTest(unittest.TestCase):
    def test_jobs_tras_medianoche_usan_el_dia_del_evento(self):
        antes = datetime(2026, 12, 22, 22, 59, tzinfo=timezone.utc)
        despues = datetime(2026, 12, 22, 23, 10, tzinfo=timezone.utc)  # 00:10 en Madrid
        self.assertEqual(d.dia_de_ci(EVENTO, antes, {}), date(2026, 12, 22))
        self.assertEqual(d.dia_de_ci(EVENTO, despues, {}), date(2026, 12, 22))

    def test_evento_viejo_o_ausente_usa_hoy(self):
        dias_despues = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
        self.assertEqual(d.dia_de_ci(EVENTO, dias_despues, {}), date(2026, 12, 25))
        self.assertEqual(d.dia_de_ci('', dias_despues, {}), date(2026, 12, 25))
        self.assertEqual(d.dia_de_ci('basura', dias_despues, {}), date(2026, 12, 25))

    def test_catalogo_hoy_manda(self):
        ahora = datetime(2026, 12, 22, 23, 10, tzinfo=timezone.utc)
        self.assertEqual(d.dia_de_ci(EVENTO, ahora, {'CATALOGO_HOY': '2026-12-20'}), date(2026, 12, 20))

    def test_la_accion_y_la_puerta_usan_el_mismo_calculo(self):
        accion = (ROOT / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        puerta = (ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8')
        for texto in (accion, puerta):
            self.assertIn('python3 scripts/dia_catalogo_ci.py', texto)
            self.assertIn('EVENTO_EN: ${{ github.event.pull_request.updated_at }}', texto)


if __name__ == '__main__':
    unittest.main()
