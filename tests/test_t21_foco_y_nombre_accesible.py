"""Contrato t21 (24/12/2026): accesibilidad comprobada con teclado en producción.

1. Plegar filtros del catálogo con teclado: el botón «Plegar filtros» desaparece al plegar y el foco caía al body
   (Playwright, 2 intentos con la página quieta). El manejador debe pasar el foco al carril «Desplegar filtros».
2. Anillo de foco del título de la tarjeta: la contención de pintado lo recortaba (ver la clase).
3. Etiqueta en el nombre (WCAG 2.5.3): un enlace o botón con aria-label debe contener su texto visible, para que quien
   usa control por voz pueda decir lo que ve. /prensa y /ai decían «Comprar en Amazon» con un nombre que no lo incluía.
"""
import html
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGINAS = ['prensa.html', 'ai/index.html', 'david-porto-diaz/index.html', 'universo/noveris/index.html']


class FocoAlPlegarFiltros(unittest.TestCase):
    def test_plegar_pasa_el_foco_al_carril(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        m = re.search(r"querySelector\('\[data-catalogue-fold\]'\)\.addEventListener\('click',(.{0,200})", js)
        self.assertIsNotNone(m, 'falta el manejador de «Plegar filtros»')
        self.assertIn('fold(true)', m.group(1))
        self.assertIn('[data-catalogue-unfold=""]', m.group(1))
        self.assertIn('.focus()', m.group(1))


class AnilloDelTituloDeTarjeta(unittest.TestCase):
    """La tarjeta lleva content-visibility:auto (contención de pintado): todo lo que sobresale de su caja no se pinta.
    El anillo de foco del título va en un ::after que cubre la tarjeta; con outline-offset positivo quedaba fuera y no se
    veía con teclado (Playwright, 6 de 6 tarjetas, escritorio y móvil). Debe ir hacia dentro."""

    def test_anillo_hacia_dentro(self):
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        self.assertRegex(css, r'\.catalogue-card\{[^}]*content-visibility:auto')
        m = re.search(r'\.catalogue-card\[data-card="libro"\] h3 a:focus-visible::after\{([^}]*)\}', css)
        self.assertIsNotNone(m, 'falta el anillo de foco del título de la tarjeta')
        self.assertIn('outline:2px solid', m.group(1))
        off = re.search(r'outline-offset:\s*(-?[\d.]+)px', m.group(1))
        self.assertIsNotNone(off)
        self.assertLessEqual(float(off.group(1)) + 2, 0, 'el anillo sobresale de la tarjeta y la contención lo recorta')


class EtiquetaEnElNombre(unittest.TestCase):
    def test_aria_label_contiene_el_texto_visible(self):
        malos = []
        for rel in PAGINAS:
            texto = (ROOT / rel).read_text(encoding='utf-8')
            for m in re.finditer(r'<(a|button)\b[^>]*\baria-label="([^"]*)"[^>]*>([^<]+)</\1>', texto):
                visible = ' '.join(html.unescape(m.group(3)).split()).lower()
                nombre = html.unescape(m.group(2)).lower()
                if visible and visible not in nombre:
                    malos.append(f'{rel}: «{m.group(3).strip()}» con aria-label «{m.group(2)}»')
        self.assertEqual(malos, [])


if __name__ == '__main__':
    unittest.main()
