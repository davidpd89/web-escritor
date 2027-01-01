"""Accesibilidad de las tarjetas del catálogo (ronda samuel73, 15/12/2026).

Clase 1, «nombre accesible que no contiene el texto visible» (WCAG 2.5.3, axe label-content-name-mismatch): el título
de la tarjeta sale abreviado con «…» y su aria-label llevaba el título completo, sin esa abreviatura.
Clase 2, «landmarks repetidos» (axe landmark-unique): cada tarjeta traía <section aria-label="Formatos y precios en Amazon">,
así que una página con 20 tarjetas tenía 20 regiones con el mismo nombre.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('catalogo_a11y_tarjetas', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

URL = 'https://www.amazon.es/dp/B0TEST1234?tag=davidporto-21'
LARGO = 'Los diarios de la boticaria (la novela original) 1: un misterio en el palacio imperial con muchas palabras'
BOOK = {'id': 'lib-1', 'titulo': LARGO, 'autores': ['Natsu Hyuuga'], 'editorial': 'Planeta', 'slug': 'x',
        'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2020-01-01', 'fecha_actualizacion': '2026-11-01',
        'formatos_compra': [{'formato': 'ebook', 'url': URL, 'precio_centimos': 1044}]}


class EtiquetaConTextoVisible(unittest.TestCase):
    def test_etiqueta_contiene_siempre_el_texto_visible(self):
        for visible, completo in [('Los diarios de la boticaria (la novela…', LARGO), ('Hola', 'Hola mundo'), ('Otro título…', 'Otro título largo')]:
            label = m.accessible_name_with_visible(visible, completo + ' en Amazon (otra pestaña)')
            self.assertIn(visible.casefold(), label.casefold())
            self.assertIn(completo, label)  # y no se pierde el título entero

    def test_si_el_visible_ya_esta_no_se_repite(self):
        self.assertEqual(m.accessible_name_with_visible('Hola', 'Hola mundo en Amazon (otra pestaña)'), 'Hola mundo en Amazon (otra pestaña)')

    def test_titulo_abreviado_de_la_tarjeta_real(self):
        visible = m.card_title(BOOK)
        self.assertTrue(visible.endswith('…'), visible)  # el caso que fallaba
        label = m.accessible_name_with_visible(visible, BOOK['titulo'] + ' en Amazon (otra pestaña)')
        self.assertIn(visible, label)


class FormatosSinLandmarkRepetido(unittest.TestCase):
    def test_tarjeta_no_es_region_y_ficha_si(self):
        card = m.format_box(BOOK, compact=True)
        self.assertNotIn('<section', card)
        self.assertIn('role="group"', card)
        self.assertIn('catalogue-formats--card', card)
        self.assertIn('Formatos y precios de', card)  # nombre con el libro: distinto en cada tarjeta
        self.assertTrue(m.format_box(BOOK).startswith('<section class="catalogue-formats"'))

    def test_dos_libros_dan_nombres_distintos(self):
        otro = {**BOOK, 'id': 'lib-2', 'titulo': 'Otro libro distinto'}
        a, b = m.format_box(BOOK, compact=True), m.format_box(otro, compact=True)
        nombre = lambda h: h.split('aria-label="', 1)[1].split('"', 1)[0]
        self.assertNotEqual(nombre(a), nombre(b))

    def test_la_fila_de_la_prueba_no_parte_el_nombre_letra_a_letra(self):
        # 29/12: con «Gratis con la prueba» en una sola línea, «Kindle+» quedaba en 16 px y salía «Ki/nd/le».
        css = (Path(__file__).resolve().parents[1] / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        self.assertIn('.catalogue-formats--card .catalogue-format.is-trial{grid-template-columns:fit-content(47%) minmax(0,1fr);}', css)
        self.assertIn('.catalogue-formats--card .catalogue-format.is-trial>span:first-child{overflow-wrap:normal;}', css)


if __name__ == '__main__':
    unittest.main()
