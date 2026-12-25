"""Contrato (25/12/2026): el alto estimado de la tarjeta de libro no puede quedarse corto.

Con content-visibility:auto, las tarjetas aun no pintadas ocupan contain-intrinsic-size. Medido en produccion (360-1280 px)
las tarjetas reales miden 815-1050 px; con 700 px el listado crecia ~3000 px al hacer scroll y, al volver con Atras desde
una ficha, el navegador restauraba el scroll sobre una pagina mas corta y el lector caia en el pie, no en su tarjeta.
"""
import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / 'assets/reading-catalogue.css').read_text(encoding='utf-8')


def estimado(regla):
    return [int(n) for n in re.findall(regla + r'[^}]*contain-intrinsic-size:auto (\d+)px', CSS)]


class AltoEstimadoTarjetaLibro(unittest.TestCase):
    def test_movil_no_queda_corto(self):
        base = estimado(r'\.catalogue-card\[data-card="libro"\]\{position:relative')
        self.assertEqual(len(base), 1)
        self.assertGreaterEqual(base[0], 800)

    def test_pantalla_ancha_no_queda_corta(self):
        ancha = re.findall(r'@media\(min-width:768px\)\{[^}]*data-card="libro"\][^}]*contain-intrinsic-size:auto (\d+)px', CSS)
        self.assertEqual(len(ancha), 1)
        self.assertGreaterEqual(int(ancha[0]), 950)


if __name__ == '__main__':
    unittest.main()
