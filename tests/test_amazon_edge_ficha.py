"""Ficha de amazon.es leída por el lector Edge (scripts/amazon_edge.py): formatos, precios, Audible y detalles."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_amazon_market import apply_audit, audit_book, page_ficha, page_is_captcha, reading_age, swatch_formats  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_edge', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

BOOK = {'id': 'lib-x', 'titulo': 'Libro de prueba', 'isbn13': '9788498382372', 'estado': 'publicado',
        'formato_edicion': 'tapa-blanda',
        'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8498382378?tag=t', 'precio_centimos': 1990}]}


def page(data, title='Libro de prueba'):
    block = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return f'<span id="productTitle">{title}</span>\n<script type="application/json" id="edge-extract">{block}</script>'


FICHA = {
    'formatos': [
        {'nombre': 'Kindle', 'asin': 'B0KINDLE01', 'precio': '9,49 €'},
        {'nombre': 'Audiolibro', 'asin': 'B0AUDIO001', 'precio': '0,00 €', 'socio': True},
        {'nombre': 'Tapa blanda', 'asin': '8498382378', 'precio': '19,90 €', 'seleccionado': True},
        {'nombre': 'Libro de bolsillo', 'asin': 'B0BOLSI001', 'precio': '12,30 €'},
        {'nombre': 'CD de audio', 'asin': 'B0CD000001', 'precio': '25,00 €'},
    ],
    'detalles': {'Editorial': 'Molino; N.º 1 edición (20 marzo 2025)', 'Fecha de publicación': '20 marzo 2025',
                 'Longitud de impresión': '496 páginas', 'Edad de lectura': 'Edad sugerida por los clientes: A partir de 16 años',
                 'Libro 5 de 5': 'Saga de prueba'},
    'mas_vendidos': [{'puesto': 71, 'categoria': 'Libros'}],
    'migas': ['Libros', 'Juvenil'],
}
AUDIBLE = {'formatos': [], 'precios_audible': ['0,00 €', '18,99 €']}


class EdgeFichaTests(unittest.TestCase):
    def test_formats_skip_audio_cd_and_pocket_does_not_take_paperback(self):
        found = swatch_formats(page(FICHA), '8498382378')
        self.assertEqual(found['tapa-blanda'], '8498382378')
        self.assertEqual(found['ebook'], 'B0KINDLE01')
        self.assertEqual(found['audiolibro'], 'B0AUDIO001')
        self.assertNotIn('B0CD000001', found.values())

    def test_ficha_details(self):
        ficha = page_ficha(page(FICHA))
        self.assertEqual(ficha['edad'], {'texto': 'Edad sugerida por los clientes: A partir de 16 años', 'min': 16, 'max': None, 'fuente': 'clientes'})
        self.assertEqual((ficha['paginas'], ficha['fecha_publicacion'], ficha['editorial']), (496, '2025-03-20', 'Molino'))
        self.assertEqual(ficha['saga'], {'nombre': 'Saga de prueba', 'numero': 5, 'total': 5})
        self.assertEqual(ficha['bolsillo'], {'asin': 'B0BOLSI001', 'precio_centimos': 1230})
        self.assertEqual(ficha['precios'], {'tapa-blanda': 1990, 'ebook': 949})
        self.assertEqual(page_ficha('<html></html>'), {})

    def test_age_range_in_months(self):
        self.assertEqual((reading_age('De 18 meses a 3 años')['min'], reading_age('De 18 meses a 3 años')['max']), (1, 3))
        self.assertEqual((reading_age('6 - 8 años')['min'], reading_age('6 - 8 años')['max']), (6, 8))

    def test_captcha_flag_of_the_block(self):
        self.assertTrue(page_is_captcha(page({'captcha': True})))
        self.assertFalse(page_is_captcha(page(FICHA)))

    def test_audible_public_price_reaches_the_audiobook_option_without_price(self):
        def fetch(url):
            return page(AUDIBLE) if url.endswith('B0AUDIO001') else page(FICHA)
        record = audit_book({**BOOK}, fetch, '2026-12-21')
        self.assertEqual(record['ficha']['precios']['audiolibro'], 1899)
        book = json.loads(json.dumps(BOOK))
        book['formatos_compra'].append({'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0AUDIO001?tag=t'})
        apply_audit(book, record, 't')
        prices = {o['formato']: o.get('precio_centimos') for o in book['formatos_compra']}
        self.assertEqual(prices['audiolibro'], 1899)
        self.assertEqual(prices['tapa-blanda'], 1990)  # el precio que ya tenía no se toca
        self.assertEqual(prices['ebook'], 949)  # formato añadido con el precio leído

    def test_only_member_price_is_never_published(self):
        def fetch(url):
            return page({'formatos': [], 'precios_audible': ['0,00 €']}) if url.endswith('B0AUDIO001') else page(FICHA)
        record = audit_book({**BOOK}, fetch, '2026-12-21')
        self.assertNotIn('audiolibro', record['ficha']['precios'])

    def test_run_reads_with_the_edge_reader(self):
        fake = mock.Mock()
        with mock.patch.dict(sys.modules, {'amazon_edge': fake}), mock.patch.object(audit, 'loop') as loop:
            audit.main(['run'])
        loop.assert_called_once()
        self.assertIs(loop.call_args.args[1], fake.fetch)
        fake.cerrar.assert_called_once()


if __name__ == '__main__':
    unittest.main()


class LectorSinScroll(unittest.TestCase):
    """La ficha recién cargada ya trae todo en el HTML (docs/decisiones/0011-amazon-fuentes-edge.md): el lector la mira
    y mueve el ratón, pero no hace scroll."""

    def test_mirar_no_scroll(self):
        import amazon_edge
        lector = amazon_edge.Lector.__new__(amazon_edge.Lector)
        enviados = []
        lector.send = lambda method, params=None: enviados.append((params or {}).get('type'))
        with mock.patch.object(amazon_edge.time, 'sleep'):
            lector.mirar()
        self.assertTrue(enviados)
        self.assertNotIn('mouseWheel', enviados)
        self.assertFalse(hasattr(amazon_edge.Lector, 'humano'))
