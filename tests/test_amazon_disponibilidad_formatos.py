"""Ficha de Amazon: histograma de estrellas, segunda mano y quién vende cada formato (docs/amazon-campos.md §3).

Solo datos, sin pintar (lo visible es diseño, con David). La lógica sí: un formato que solo venden otros vendedores
(«1 opción a partir de…») queda marcado en el libro y la web no lo enlaza. Fixtures HTML sintéticos: el extractor
del Edge (scripts/amazon_edge_extraer.js) corre sobre tests/fixtures/amazon-ficha-disponibilidad.html con un DOM
mínimo de cheerio (tests/fixtures/edge-extraer-dom.mjs) y su JSON pasa por page_ficha como en la lectura real."""
import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_amazon_market as market  # noqa: E402
from campos_ficha_amazon import campos_invalidos  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_disp', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
bspec = importlib.util.spec_from_file_location('build_catalogue_disp', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(bspec)
bspec.loader.exec_module(builder)

FIXTURE = ROOT / 'tests/fixtures/amazon-ficha-disponibilidad.html'


def con_bloque(html, data):
    block = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return f'{html}\n<script type="application/json" id="edge-extract">{block}</script>'


def extraer_con_node():
    if not shutil.which('node'):
        raise unittest.SkipTest('sin node')
    r = subprocess.run(['node', str(ROOT / 'tests/fixtures/edge-extraer-dom.mjs'), str(ROOT / 'scripts/amazon_edge_extraer.js'), str(FIXTURE)],
                       capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
    if r.returncode and 'cheerio' in r.stderr:
        raise unittest.SkipTest('sin cheerio en node_modules')
    if r.returncode:
        raise AssertionError(r.stderr[-2000:])
    return json.loads(r.stdout)


# El mismo JSON que da el extractor sobre el fixture (por si node o cheerio no están): mantenido a mano y contrastado
# con el real en test_extractor_real_coincide.
EXTRACTO = {
    'formatos': [
        {'nombre': 'Tapa blanda', 'asin': '8400000001', 'precio': '19,90 €', 'socio': False, 'seleccionado': True, 'texto': 'Tapa blanda 19,90 €'},
        {'nombre': 'Tapa dura', 'asin': '8400000002', 'precio': '31,50 €', 'socio': False, 'seleccionado': False,
         'texto': 'Tapa dura 31,50 € 1 opción a partir de 31,50 €'},
        {'nombre': 'Versión Kindle', 'asin': 'B0KINDLE01', 'precio': '9,49 €', 'socio': False, 'seleccionado': False, 'texto': 'Versión Kindle 9,49 €'},
        {'nombre': 'Libro de bolsillo', 'asin': '8400000003', 'precio': None, 'socio': False, 'seleccionado': False,
         'texto': 'Libro de bolsillo Actualmente no disponible.'},
    ],
    'histograma': ['5 estrellas61%', '4 estrellas22%', '3 estrellas9%', '2 estrellas3%', '1 estrella5%'],
    'segunda_mano': 'Nuevo y de segunda mano (7) desde 14,09 €',
    'disponibilidad': 'En stock',
}


class LecturaDeLaFicha(unittest.TestCase):
    def setUp(self):
        self.ficha = market.page_ficha(con_bloque(FIXTURE.read_text(encoding='utf-8'), EXTRACTO))

    def test_extractor_real_coincide(self):
        real = extraer_con_node()
        for campo in EXTRACTO:
            self.assertEqual(real[campo], EXTRACTO[campo], campo)

    def test_disponibilidad_por_formato(self):
        self.assertEqual(self.ficha['disponibilidad_formatos'], [
            {'formato': 'tapa-blanda', 'asin': '8400000001', 'estado': 'amazon'},
            {'formato': 'tapa-dura', 'asin': '8400000002', 'estado': 'terceros'},
            {'formato': 'ebook', 'asin': 'B0KINDLE01', 'estado': 'amazon'},
            {'formato': 'bolsillo', 'asin': '8400000003', 'estado': 'agotado'},
        ])

    def test_el_precio_de_un_tercero_no_entra(self):
        self.assertEqual(self.ficha['precios'], {'tapa-blanda': 1990, 'ebook': 949})

    def test_histograma_y_segunda_mano(self):
        self.assertEqual(self.ficha['histograma'], {'5': 61, '4': 22, '3': 9, '2': 3, '1': 5})
        self.assertEqual(self.ficha['segunda_mano_centimos'], 1409)

    def test_cada_clave_tiene_destino(self):
        self.assertFalse(set(self.ficha) - set(market.CAMPOS_FICHA) - {'campos_nuevos'})

    def test_caja_de_compra_de_terceros_marca_la_seleccionada(self):
        data = dict(EXTRACTO, disponibilidad='Disponible a través de otros vendedores.')
        estados = market.page_ficha(con_bloque('', data))['disponibilidad_formatos']
        self.assertEqual(estados[0], {'formato': 'tapa-blanda', 'asin': '8400000001', 'estado': 'terceros'})

    def test_histograma_a_medias_o_aria_label(self):
        self.assertEqual(market.ficha_histograma(['5 estrellas 70%']), {})  # a medias: no suma ~100
        self.assertEqual(market.ficha_histograma(['5 estrellas 70%', '4 estrellas 10%']), {})
        filas = [f'El {p} por ciento de las reseñas tienen {e} estrellas' for e, p in zip('54321', (50, 20, 10, 10, 10))]
        self.assertEqual(market.ficha_histograma(filas), {'5': 50, '4': 20, '3': 10, '2': 10, '1': 10})

    def test_histograma_sin_las_filas_al_cero(self):
        # Amazon no pinta las filas al 0 % (B0FPTFMDFV y 8467977957, fichas guardadas el 25/12): antes se perdían.
        filas = ['5 estrellas representan el 75% de las valoraciones', '4 estrellas representan el 19% de las valoraciones',
                 '3 estrellas representan el 5% de las valoraciones', '2 estrellas representan el 1% de las valoraciones']
        self.assertEqual(market.ficha_histograma(filas), {'5': 75, '4': 19, '3': 5, '2': 1, '1': 0})
        self.assertEqual(market.ficha_histograma(['5 estrellas representan el 100% de las valoraciones']),
                         {'5': 100, '4': 0, '3': 0, '2': 0, '1': 0})

    def test_segunda_mano_sin_usados_no_cuenta(self):
        self.assertIsNone(market.ficha_segunda_mano('Ver todas las opciones de compra'))
        self.assertEqual(market.ficha_segunda_mano('Segunda mano desde 7,50 €'), 750)

    def test_otros_nuevos_desde_no_es_solo_terceros(self):
        estados = market.ficha_disponibilidad([('tapa-dura', {'nombre': 'Tapa dura', 'asin': '8400000009', 'precio': '22,00 €',
                                                               'texto': 'Tapa dura 22,00 € Otros nuevos desde 21,00 €'})], None)
        self.assertEqual(estados[0]['estado'], 'amazon')


def libro():
    tag = 'tag=escritor-21'
    return {'id': 'casa-lago', 'formato_edicion': 'tapa-blanda', 'url_amazon_afiliada': f'https://www.amazon.es/dp/8400000001?{tag}',
            'formatos_compra': [
                {'formato': 'tapa-blanda', 'url': f'https://www.amazon.es/dp/8400000001?{tag}', 'fuente_url': 'https://www.amazon.es/dp/8400000001',
                 'fecha_verificacion': '2026-12-20', 'precio_centimos': 1990},
                {'formato': 'tapa-dura', 'url': f'https://www.amazon.es/dp/8400000002?{tag}', 'fuente_url': 'https://www.amazon.es/dp/8400000002',
                 'fecha_verificacion': '2026-12-20', 'precio_centimos': 3150},
                {'formato': 'ebook', 'url': f'https://www.amazon.es/dp/B0KINDLE01?{tag}', 'fuente_url': 'https://www.amazon.es/dp/B0KINDLE01',
                 'fecha_verificacion': '2026-12-20', 'precio_centimos': 949},
            ]}


class MarcaEnElLibro(unittest.TestCase):
    def setUp(self):
        self.ficha = market.page_ficha(con_bloque('', EXTRACTO))
        self.record = {'estado': 'ok', 'asin': '8400000001', 'fecha': '2026-12-23T10:00:00', 'ficha': self.ficha}

    def test_marca_por_asin_y_no_enlaza(self):
        book = libro()
        self.assertIn('solo_terceros', audit.apply_ficha(book, self.record))
        self.assertEqual(book['formatos_solo_terceros'], {'fecha': '2026-12-23', 'formatos': ['tapa-dura']})
        self.assertEqual(campos_invalidos(book), [])
        self.assertEqual([o['formato'] for o in builder.purchase_formats(book)], ['tapa-blanda', 'ebook'])
        self.assertIn('8400000001', builder.amazon_destination(book))

    def test_releer_sin_cambios_no_toca_y_vendido_desmarca(self):
        book = libro()
        audit.apply_ficha(book, self.record)
        self.assertNotIn('solo_terceros', audit.apply_ficha(book, self.record))
        vendido = [dict(e, estado='amazon') for e in self.ficha['disponibilidad_formatos']]
        self.assertIn('solo_terceros', audit.apply_ficha(book, dict(self.record, ficha=dict(self.ficha, disponibilidad_formatos=vendido))))
        self.assertNotIn('formatos_solo_terceros', book)

    def test_lectura_que_no_ve_el_formato_conserva_la_marca(self):
        book = libro()
        audit.apply_ficha(book, self.record)
        parcial = [e for e in self.ficha['disponibilidad_formatos'] if e['asin'] != '8400000002']
        audit.apply_ficha(book, dict(self.record, ficha=dict(self.ficha, disponibilidad_formatos=parcial)))
        self.assertEqual(book['formatos_solo_terceros']['formatos'], ['tapa-dura'])

    def test_ficha_antigua_sin_disponibilidad_no_toca(self):
        book = libro()
        book['formatos_solo_terceros'] = {'fecha': '2026-12-01', 'formatos': ['ebook']}
        ficha = {k: v for k, v in self.ficha.items() if k != 'disponibilidad_formatos'}
        audit.apply_ficha(book, dict(self.record, ficha=ficha))
        self.assertEqual(book['formatos_solo_terceros']['formatos'], ['ebook'])

    def test_edicion_propia_solo_de_terceros_va_a_la_busqueda(self):
        book = libro()
        book['amazon_busqueda_isbn'] = 'https://www.amazon.es/s?k=9788400000001&tag=escritor-21'
        book['formatos_compra'] = [o for o in book['formatos_compra'] if o['formato'] != 'tapa-blanda']
        terceros = [dict(e, estado='terceros') if e['asin'] == '8400000001' else e for e in self.ficha['disponibilidad_formatos']]
        audit.apply_ficha(book, dict(self.record, ficha=dict(self.ficha, disponibilidad_formatos=terceros)))
        self.assertEqual(book['formatos_solo_terceros']['formatos'], ['tapa-dura', 'tapa-blanda'])
        self.assertIn('/s?k=9788400000001', builder.amazon_destination(book))

    def test_campo_mal_formado(self):
        self.assertEqual(campos_invalidos({'formatos_solo_terceros': {'fecha': '2026-12-23', 'formatos': []}}), ['formatos_solo_terceros inválido'])


if __name__ == '__main__':
    unittest.main()
