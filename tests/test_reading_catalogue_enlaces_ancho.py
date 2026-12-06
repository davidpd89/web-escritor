"""Los enlaces en bloque del catálogo no pueden ser más anchos que su contenedor.

06/12/2026 (#1857): en la ficha de J. K. Rowling, «Harry Potter y la piedra filosofal: Edición con marcapáginas de
regalo» desbordaba 17 px a 320 px con texto al 200 % + espaciado WCAG. El enlace es inline-block y mide lo que su
palabra más larga; `overflow-wrap:break-word` (v1-base.css) no rebaja ese mínimo. Topado a max-width:100 %, sí parte.
La puerta text-resilience lo comprueba en navegador; esto evita que la regla se pierda en una limpieza de CSS.
"""
import re
import unittest
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / 'assets' / 'reading-catalogue.css'


class EnlacesAnchoTest(unittest.TestCase):
    def test_enlaces_en_bloque_topados_al_contenedor(self):
        css = CSS.read_text(encoding='utf-8')
        regla = re.search(r'html\.v1 \.reading-catalogue :is\(([^)]*)\)>a\{([^}]*)\}', css)
        self.assertIsNotNone(regla, 'falta el tope de ancho de los enlaces del catálogo')
        self.assertIn('max-width:100%', regla.group(2))
        for contenedor in ('li', 'p', 'dd', 'strong'):
            self.assertIn(contenedor, regla.group(1).split(','))


if __name__ == '__main__':
    unittest.main()
