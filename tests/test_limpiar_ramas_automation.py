"""Caducidad de ramas automation/*: solo PR cerradas hace tiempo; nunca puntos de guardado ni ramas sin PR."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import limpiar_ramas_automation as limpiar  # noqa: E402

AHORA = datetime(2026, 12, 5, tzinfo=timezone.utc)


def pr(rama, estado, cerrada=None):
    return {'headRefName': rama, 'state': estado, 'closedAt': cerrada}


class CaducadasTest(unittest.TestCase):
    def test_reglas(self):
        vieja, reciente = '2026-11-01T00:00:00Z', '2026-12-01T00:00:00Z'
        ramas = ['automation/reading-catalogue-a', 'automation/reading-catalogue-b', 'automation/radar-clock-c',
                 'automation/reading-datos-d', 'automation/reading-atascado-e', 'automation/telegram-delivery-state',
                 'automation/sin-pr', 'automation/reabierta', 'fix/ajena']
        prs = [pr('automation/reading-catalogue-a', 'CLOSED', vieja),
               pr('automation/reading-catalogue-b', 'MERGED', reciente),
               pr('automation/radar-clock-c', 'MERGED', vieja),
               pr('automation/reading-datos-d', 'CLOSED', vieja),
               pr('automation/reading-atascado-e', 'CLOSED', vieja),
               pr('automation/reabierta', 'CLOSED', vieja), pr('automation/reabierta', 'OPEN'),
               pr('fix/ajena', 'CLOSED', vieja)]
        self.assertEqual(limpiar.caducadas(ramas, prs, AHORA, 14),
                         ['automation/radar-clock-c', 'automation/reading-catalogue-a'])

    def test_la_ultima_pr_manda(self):
        prs = [pr('automation/x', 'CLOSED', '2026-11-01T00:00:00Z'), pr('automation/x', 'CLOSED', '2026-12-04T00:00:00Z')]
        self.assertEqual(limpiar.caducadas(['automation/x'], prs, AHORA, 14), [])


if __name__ == '__main__':
    unittest.main()
