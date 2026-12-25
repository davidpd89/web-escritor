"""El submenú de la cabecera abierto con clic debe llevar el foco al botón.

Safari (y Firefox en Mac) no dan el foco a un <button> al hacer clic; el cierre con Escape escucha
`keydown` en el <li>, así que sin foco dentro de él Escape no llegaba y el submenú se quedaba abierto.
Comprobado en WebKit el 25/12/2026 (informe .ci/qa-visitante-resto-2026-12-25.md).
"""
import re
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / 'assets' / 'v1-shell.js'


class SubmenuFocoClic(unittest.TestCase):
    def test_clic_que_abre_enfoca_el_boton(self):
        src = JS.read_text(encoding='utf-8')
        m = re.search(r"trigger\.addEventListener\('click'.*?\n      \}\);", src, re.S)
        self.assertIsNotNone(m, 'no se encuentra el manejador de clic del botón del submenú')
        self.assertRegex(m.group(0), r"if \(willOpen\) trigger\.focus\(", 'al abrir con clic el botón debe recibir el foco')


if __name__ == '__main__':
    unittest.main()
