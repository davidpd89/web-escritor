"""Accesibilidad de uso real (24/12): nombre accesible que contiene el texto visible (WCAG 2.5.3), zonas táctiles de 24 px
(WCAG 2.5.8) y texto que sigue entero con el espaciado ampliado (WCAG 1.4.12). Lo midió axe-core contra la web publicada."""
import html as htmllib
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('brc_a11y_real', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

LIBRO = {'id': 'isbn-9780000000002', 'slug': 'prueba-9780000000002', 'titulo': 'Prueba: un subtítulo', 'autores': ['Ana Pruebas'],
         'editorial': 'Sello', 'isbn13': '9780000000002', 'portada_local': '/assets/reading-covers/x.webp', 'portada_ancho': 800,
         'portada_alto': 1200, 'edicion': 'Tapa blanda', 'formato_edicion': 'tapa-blanda',
         'portada_fuente_url': 'https://images-na.ssl-images-amazon.com/images/I/x.jpg',
         'autorizacion_o_base_uso': 'Cubierta de la edición tomada de su ficha de Amazon.es'}


def texto_visible_y_nombre(html):
    enlace = re.search(r'<a class="catalogue-list-buy"[^>]*aria-label="([^"]*)"[^>]*>(.*?)</a>', html, re.S)
    visible = htmllib.unescape(re.sub(r'<span aria-hidden="true">.*?</span>|<[^>]+>', '', enlace.group(2)))
    return ' '.join(visible.split()), htmllib.unescape(enlace.group(1))


class NombreContieneTextoVisibleTest(unittest.TestCase):
    def lista(self, sufijo, **kw):
        original = (m.amazon_destination, m.buy_suffix)
        m.amazon_destination = lambda _b: 'https://www.amazon.es/dp/B0TEST12345?tag=davidporto-21'
        m.buy_suffix = lambda _b, _a: sufijo
        try:
            return m.list_book(dict(LIBRO), '2026-12-11', 'x', **kw)
        finally:
            m.amazon_destination, m.buy_suffix = original

    def test_boton_de_compra_empieza_por_su_texto_visible(self):
        for sufijo in (' · Tapa dura', ' · Tapa blanda · 15,00 €', ''):
            visible, nombre = texto_visible_y_nombre(self.lista(sufijo))
            self.assertIn(visible.casefold(), nombre.casefold(), (sufijo, visible, nombre))
            self.assertIn('Prueba: un subtítulo', nombre)
            self.assertIn('otra pestaña', nombre)

    def test_proximamente_empieza_por_su_texto_visible(self):
        visible, nombre = texto_visible_y_nombre(self.lista(' · Tapa dura', upcoming=True))
        self.assertIn(visible.casefold(), nombre.casefold(), (visible, nombre))


class PortadaConInsigniasTest(unittest.TestCase):
    def test_el_js_pone_las_insignias_visibles_delante_del_nombre_de_la_portada(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        funcion = re.search(r'function syncCoverNames\(scope\) \{(.*?)\n  \}\n', js, re.S)
        self.assertIsNotNone(funcion, 'falta syncCoverNames')
        cuerpo = funcion.group(1)
        self.assertIn('.catalogue-card__cover', cuerpo)
        self.assertIn('.catalogue-badge, .catalogue-novelty', cuerpo)
        self.assertIn('!n.hidden', cuerpo)
        render = re.search(r'function renderNovelty\(scope = root\) \{(.*?)\n  \}\n', js, re.S).group(1)
        self.assertIn('syncCoverNames(scope)', render, 'cada vez que cambia la cinta se recalcula el nombre')

    def test_insignias_de_la_portada_van_separadas_por_espacio(self):
        self.assertEqual(m.cover_badges('<span>Más vendido</span>', '', '<span>Novedad</span>'), ' <span>Más vendido</span> <span>Novedad</span>')
        self.assertEqual(m.cover_badges('', '', ''), '')


class ZonasTactilesYEspaciadoTest(unittest.TestCase):
    def css(self, nombre):
        return (ROOT / 'assets' / nombre).read_text(encoding='utf-8')

    def test_autor_de_la_tarjeta_mide_al_menos_24_px(self):
        css = self.css('reading-catalogue.css')
        regla = re.search(r'\.catalogue-card\[data-card="libro"\] \.catalogue-author a\{([^}]*)\}', css).group(1)
        self.assertIn('display:inline-block', regla)  # en línea, el recorte de la línea (overflow:hidden) dejaba 20 px

    def test_migas_no_se_pisan_al_partirse_en_filas(self):
        css = self.css('v1-components.css')
        regla = re.search(r'\.book-breadcrumb ol\{[^}]*gap:([\d.]+)rem', css)
        self.assertGreaterEqual(float(regla.group(1)), 0.6)  # enlaces de 25 px: la fila siguiente no los tapa

    def test_fecha_y_valoracion_de_la_tarjeta_crecen_con_el_espaciado_ampliado(self):
        css = self.css('reading-catalogue.css')
        self.assertNotRegex(css, r'catalogue-when:empty\{[^}]*[;{]height:1\.4em')
        self.assertNotRegex(css, r'catalogue-rating-line\{height:\.95rem')
        self.assertIn('min-height:1.4em', css)
        # La nota va en la línea de la fecha (David, 24/12): crece con ella.
        self.assertNotRegex(css, r'catalogue-card-rating\{[^}]*[;{]height:')


if __name__ == '__main__':
    unittest.main()
