"""Listas de autor, sello y género: portada y título abren Amazon y el formato va junto al precio."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('brc_listas', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def libro(**extra):
    base = {'id': 'isbn-9780000000002', 'slug': 'prueba-9780000000002', 'titulo': 'Prueba: un subtítulo', 'autores': ['Ana Pruebas'],
            'editorial': 'Sello', 'isbn13': '9780000000002', 'portada_local': '/assets/reading-covers/x.webp', 'portada_ancho': 800,
            'portada_alto': 1200, 'edicion': 'Tapa blanda', 'formato_edicion': 'tapa-blanda',
            'portada_fuente_url': 'https://images-na.ssl-images-amazon.com/images/I/x.jpg',
            'autorizacion_o_base_uso': 'Cubierta de la edición tomada de su ficha de Amazon.es'}
    return {**base, **extra}


class ListasAmazonTest(unittest.TestCase):
    def test_title_and_cover_open_amazon_and_ficha_stays_reachable(self):
        b = libro()
        destino = 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        original = m.amazon_destination
        m.amazon_destination = lambda _b: destino
        try:
            html = m.list_book(b, '2026-12-11', 'metadatos')
        finally:
            m.amazon_destination = original
        titulo = re.search(r'<a class="catalogue-list-book" href="([^"]+)"([^>]*)>', html)
        self.assertEqual(m.html.unescape(titulo.group(1)), destino)
        self.assertIn('sponsored', titulo.group(2))
        self.assertIn('_blank', titulo.group(2))
        self.assertIn(f'href="{m.url(b)}"', html)
        self.assertIn('>Ver ficha<span class="sr-only"> de Prueba: un subtítulo</span>', html)
        # sin precio comprobado el texto sigue diciendo el formato; nunca un precio sin formato
        self.assertNotRegex(html, r'>\s*\d+,\d\d €')

    def test_format_and_price_travel_together(self):
        b = libro()
        original_dest, original_suffix = m.amazon_destination, m.buy_suffix
        m.amazon_destination = lambda _b: 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        m.buy_suffix = lambda _b, _a: ' · Tapa blanda · 15,00 €'
        try:
            html = m.list_book(b, '2026-12-11', 'x')
        finally:
            m.amazon_destination, m.buy_suffix = original_dest, original_suffix
        self.assertIn('<span class="catalogue-list-buy__fmt">Tapa blanda · 15,00 €</span> en Amazon', html)
        self.assertIn('aria-label="Tapa blanda · 15,00 € en Amazon: «Prueba: un subtítulo» (otra pestaña)"', html)

    def test_every_new_tab_link_names_the_new_tab(self):
        original = m.amazon_destination
        m.amazon_destination = lambda _b: 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        try:
            html = m.list_book(libro(), '2026-12-11', 'x', new_tab=True)
        finally:
            m.amazon_destination = original
        for enlace in re.findall(r'<a [^>]*target="_blank"[^>]*>.*?</a>', html, re.S):
            self.assertIn('otra pestaña', enlace)

    def test_without_amazon_link_the_title_opens_the_ficha(self):
        b = libro()
        original = m.amazon_destination
        m.amazon_destination = lambda _b: ''
        try:
            html = m.list_book(b, '2026-12-11', 'x')
        finally:
            m.amazon_destination = original
        self.assertIn(f'<li><a href="{m.url(b)}">', html)
        self.assertNotIn('amazon', html)

    def test_upcoming_has_no_price(self):
        b = libro()
        original = m.amazon_destination
        m.amazon_destination = lambda _b: 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        try:
            html = m.list_book(b, '2026-12-11', 'x', upcoming=True)
        finally:
            m.amazon_destination = original
        self.assertIn('Ver en Amazon', html)
        self.assertNotIn('catalogue-list-buy__fmt', html)


if __name__ == '__main__':
    unittest.main()
