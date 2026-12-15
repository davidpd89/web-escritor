"""Los informes de QA solo se escriben en qa-artifacts/ (16/12/2026, SonarCloud path traversal en #2326/#2327)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'qa'))
import salida_qa  # noqa: E402


class SalidaQaTest(unittest.TestCase):
    def test_solo_cuenta_el_nombre(self):
        self.assertEqual(salida_qa.ruta('../../etc/x.json'), salida_qa.DIR / 'x.json')
        self.assertEqual(salida_qa.ruta('C:/Windows/y.json'), salida_qa.DIR / 'y.json')

    def test_nombre_vacio_falla(self):
        for malo in ('', '..', 'a/..'):
            with self.assertRaises(ValueError):
                salida_qa.ruta(malo)


if __name__ == '__main__':
    unittest.main()
