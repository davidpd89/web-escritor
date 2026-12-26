"""Banderas de las traducciones, filtros «Traducido a» y «Kindle Unlimited» y «Solo con descuento» (David, 25/12)."""
import re
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

from test_ficha_por_donde_empezar import HOY, builder, ficha

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import campos_ficha_amazon  # noqa: E402
import idiomas_libro  # noqa: E402


def libro(*codigos, **extra):
    return ficha(1, 'Este', otros_idiomas=[{'idioma': c, 'asin': f'B0000000{i:02d}'} for i, c in enumerate(codigos)], **extra)


class Banderas(unittest.TestCase):
    def test_cooficiales_ingles_y_luego_el_resto_con_tres_como_mucho(self):
        html = idiomas_libro.en_portada(libro('de', 'fr', 'en', 'eu', 'ca'))
        self.assertEqual(re.findall(r'lang-flag--(\w+)', html), ['ca', 'eu', 'en'])
        self.assertIn('data-more="+2"', html)
        self.assertIn('title="También en catalán, euskera, inglés, francés y alemán"', html)

    def test_sin_traducciones_o_sin_bandera_no_hay_nada_en_la_portada(self):
        self.assertEqual(idiomas_libro.en_portada(ficha(1, 'Este')), '')
        self.assertEqual(idiomas_libro.en_portada(libro('la')), '')
        self.assertNotIn('data-more', idiomas_libro.en_portada(libro('en')))

    def test_la_ficha_enlaza_cada_edicion_con_etiqueta(self):
        html = idiomas_libro.en_ficha(libro('la', 'en'), 'prueba-21')
        self.assertLess(html.index('Inglés'), html.index('Latín'))
        self.assertIn('href="https://www.amazon.es/dp/B000000001?tag=prueba-21"', html)
        self.assertEqual(idiomas_libro.en_ficha(libro('en'), ''), '')

    def test_en_la_ficha_van_detras_del_boton_de_compra(self):
        """26/12: once idiomas entre los formatos y el botón lo sacaban de la primera pantalla del móvil."""
        codigo = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        caja = codigo[codigo.index('def format_box('):codigo.index('def languages_box(')]
        self.assertNotIn('idiomas_libro.en_ficha', caja)
        compra = next(l for l in codigo.splitlines() if l.strip().startswith('buy=') and 'languages_box(b)' in l)
        self.assertLess(compra.index('+button+'), compra.index('languages_box(b)'))

    def test_toda_lengua_que_acepta_el_lector_tiene_nombre(self):
        self.assertEqual(set(campos_ficha_amazon.LENGUAS.values()) - {'es'} - set(idiomas_libro.IDIOMAS), set())

    def test_el_sprite_y_su_css_tienen_una_fila_por_bandera(self):
        alto = struct.unpack('>I', (ROOT / 'assets/banderas-idiomas.png').read_bytes()[20:24])[0]
        self.assertEqual(alto, 39 * len(idiomas_libro.BANDERAS))
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        for i, c in enumerate(idiomas_libro.BANDERAS[1:], 1):
            self.assertIn(f'.lang-flag--{c}{{background-position:0 -{13 * i}px;}}', css)


class Filtros(unittest.TestCase):
    def test_tokens_y_casillas_solo_con_libros(self):
        with mock.patch.object(builder, 'HOY', HOY):
            b = libro('fr', 'en', formatos_en_suscripcion={'ebook': HOY})
            self.assertEqual(builder.extra_tokens(b), [('suscripcion', 'kindle-unlimited'), ('idioma', 'idioma-en'), ('idioma', 'idioma-fr')])
            self.assertEqual(builder.extra_tokens(ficha(2, 'Otro', formatos_en_suscripcion={'ebook': '2020-01-01'})), [])
        self.assertEqual(idiomas_libro.opciones_filtro({('idioma', 'idioma-fr'): 9, ('idioma', 'idioma-en'): 1}),
                         [('idioma-en', 'Inglés'), ('idioma-fr', 'Francés')])

    def test_solo_con_descuento_no_depende_de_los_libros_de_la_pagina(self):
        """25/12: ninguno de los 20 de la portada tenía descuento y la casilla no salía, con 1.240 ofertas en el catálogo."""
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        self.assertIn("hasDiscounts = 'catalogueDiscounts' in root.dataset || ", js)
        for hay in (True, False):
            with mock.patch.object(builder, 'format_discounts', lambda b, anchor=None: 'ebook:50' if hay else ''):
                ctx = builder.hub_context({'libros': [], 'libro_categorias': [], 'categorias': []}, [ficha(1, 'Este')])
            self.assertIs(ctx['discounts'], hay)


if __name__ == '__main__':
    unittest.main()
