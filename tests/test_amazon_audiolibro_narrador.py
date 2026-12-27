"""Narrador y duración del audiolibro (t25): se leen de la ficha del audiolibro (por su ASIN) y llegan al libro por el
mismo camino que el resto de campos de la ficha. HTML sintético, no un libro real."""
import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_amazon_market as market  # noqa: E402
from campos_ficha_amazon import CAMPOS_LIBRO_FICHA, campos_invalidos  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_audio', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

FIXTURE = ROOT / 'tests/fixtures/amazon-ficha-audiolibro.html'


def con_bloque(data, titulo='Libro de prueba'):
    block = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return f'<span id="productTitle">{titulo}</span>\n<script type="application/json" id="edge-extract">{block}</script>'


class DuracionTests(unittest.TestCase):
    def test_formatos(self):
        for texto, minutos in [('8 horas y 15 minutos', 495), ('55 minutos', 55), ('1 hora', 60), ('8 h y 15 min', 495),
                               ('12 horas, 5 minutos', 725), ('2 hrs 30 mins', 150)]:
            self.assertEqual(market.duracion_minutos(texto), minutos, texto)

    def test_sin_duracion_creible(self):
        for texto in ('', None, 'mañana', 'sin dato', '0 minutos', '900 horas'):
            self.assertIsNone(market.duracion_minutos(texto), texto)

    def test_narradores(self):
        self.assertEqual(market.nombres_narradores('Narrado por: Ana Gómez'), ['Ana Gómez'])
        self.assertEqual(market.nombres_narradores('Ana Gómez, Luis Pérez y Eva Ruiz'), ['Ana Gómez', 'Luis Pérez', 'Eva Ruiz'])
        self.assertEqual(market.nombres_narradores('Ana Gómez; Ana Gómez'), ['Ana Gómez'])


class FichaAudiolibroTests(unittest.TestCase):
    def test_ver_todo_no_es_un_narrador(self):
        self.assertEqual(market.nombres_narradores('Esther Cordero, ver todo'), ['Esther Cordero'])

    def test_detalles_y_firma(self):
        datos = {'detalles': {'Narrado por': 'Ana Gómez', 'Duración de la escucha': '8 horas y 15 minutos'},
                 'firma': [{'nombre': 'Luis Pérez', 'rol': 'Narrador'}, {'nombre': 'Autora', 'rol': 'Autor'}]}
        self.assertEqual(market.ficha_audiolibro(datos), {'narradores': ['Ana Gómez', 'Luis Pérez'], 'duracion_min': 495})

    def test_ficha_impresa_no_trae_nada(self):
        self.assertEqual(market.ficha_audiolibro({'detalles': {'Editorial': 'X', 'Longitud de impresión': '300 páginas'}}), {})

    def test_extractor_real_sobre_html_sintetico(self):
        if not shutil.which('node'):
            self.skipTest('sin node')
        r = subprocess.run(['node', str(ROOT / 'tests/fixtures/edge-extraer-dom.mjs'), str(ROOT / 'scripts/amazon_edge_extraer.js'), str(FIXTURE)],
                           capture_output=True, text=True, encoding='utf-8', cwd=ROOT)
        if r.returncode and 'cheerio' in r.stderr:
            self.skipTest('sin cheerio en node_modules')
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(market.ficha_audiolibro(json.loads(r.stdout)), {'narradores': ['Ana Gómez'], 'duracion_min': 55})

    def test_audit_book_lee_la_ficha_del_audiolibro(self):
        papel = {'formatos': [{'nombre': 'Tapa blanda', 'asin': '8498382378', 'precio': '19,90 €', 'seleccionado': True},
                              {'nombre': 'Audiolibro', 'asin': 'B0AUDIO001', 'precio': '0,00 €', 'socio': True}],
                 'detalles': {'Longitud de impresión': '300 páginas'}}
        audio = {'formatos': [], 'precios_audible': ['0,00 €', '18,99 €'],
                 'detalles': {'Narrador': 'Ana Gómez', 'Duración': '8 horas y 15 minutos'}}
        paginas = {'8498382378': con_bloque(papel), 'B0AUDIO001': con_bloque(audio)}
        libro = {'id': 'lib-x', 'titulo': 'Libro de prueba', 'isbn13': '9788498382372', 'estado': 'publicado', 'formato_edicion': 'tapa-blanda',
                 'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8498382378', 'precio_centimos': 1990}]}
        registro = market.audit_book(libro, lambda url: paginas[url.rsplit('/', 1)[1]], '2026-12-25')
        self.assertEqual(registro['ficha']['narradores'], ['Ana Gómez'])
        self.assertEqual(registro['ficha']['duracion_min'], 495)
        puestos = audit.apply_ficha(libro, registro)
        self.assertEqual(libro['narradores'], ['Ana Gómez'])
        self.assertEqual(libro['duracion_audiolibro_min'], 495)
        self.assertIn('narradores', puestos)
        self.assertEqual(campos_invalidos(libro), [])

    def test_no_pisa_lo_que_ya_hay(self):
        libro = {'id': 'x', 'narradores': ['Otra'], 'duracion_audiolibro_min': 10}
        audit.apply_ficha_completa(libro, {'asin': 'B0AUDIO001', 'fecha': '2026-12-25'}, {'narradores': ['Ana'], 'duracion_min': 99}, {})
        self.assertEqual((libro['narradores'], libro['duracion_audiolibro_min']), (['Otra'], 10))

    def test_la_voz_es_la_de_la_grabacion_enlazada(self):
        def libro():
            return {'id': 'x', 'narradores': ['Leyla Rangel'], 'duracion_audiolibro_min': 541,
                    'formatos_compra': [{'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0GXC55332?tag=x'}]}
        voces = ['Alicia Valadés', 'Laia Flórez']
        for codigo, minutos, esperado in (('B0GXC55332', 522, (voces, 522)), ('B0GXC55332', None, (voces, None)),
                                          ('B0CKFX6PZS', 522, (['Leyla Rangel'], 541))):
            b = libro()
            audit.apply_ficha_completa(b, {'asin': 'X', 'fecha': '2026-12-28', 'amazon': {'audiolibro': codigo}}, {'narradores': voces, 'duracion_min': minutos}, {})
            self.assertEqual((b['narradores'], b.get('duracion_audiolibro_min')), esperado)

    def test_la_grabacion_en_otra_lengua_no_es_de_este_libro(self):
        """«Los perversos narcisistas» enlazaba la grabación francesa, con su narrador y su precio (27/12)."""
        def paginas(idioma):
            selector = '<div id="tmm-grid-swatch-AUDIO_DOWNLOAD"><a href="/dp/B0AUDIO001"></a></div>'
            ficha = con_bloque({'detalles': {'Idioma': 'Español', 'ISBN-13': '978-8401043116'}, 'precios_audible': []}) + selector
            audio = con_bloque({'detalles': {'Idioma': idioma, 'Narrado por': 'Xavier Percy'}, 'precios_audible': ['12,31 €']})
            return lambda url: audio if 'B0AUDIO001' in url else ficha
        def libro():
            return {'id': 'x', 'isbn13': '9788401043116', 'idioma': 'es', 'titulo': 'Libro de prueba', 'autores': ['A'], 'formato_edicion': 'tapa-blanda',
                    'narradores': ['Xavier Percy'], 'duracion_audiolibro_min': 287,
                    'formatos_compra': [{'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0AUDIO001?tag=t-21'}]}
        with mock.patch.object(market, 'swatch_formats', return_value={'tapa-blanda': '8401043115', 'audiolibro': 'B0AUDIO001'}), \
                mock.patch.object(market, 'page_ficha', side_effect=lambda _d: {'precios': {'audiolibro': 1231}}):
            frances = market.audit_book(libro(), paginas('Francés'), '2026-12-27')
            castellano = market.audit_book(libro(), paginas('Español'), '2026-12-27')
        self.assertEqual((frances['audiolibro_ajeno'], frances['amazon'], frances['ficha']['precios']), ('B0AUDIO001', {'tapa-blanda': '8401043115'}, {}))
        self.assertNotIn('narradores', frances['ficha'])
        self.assertEqual((castellano['amazon']['audiolibro'], castellano['ficha']['narradores']), ('B0AUDIO001', ['Xavier Percy']))
        self.assertNotIn('idioma_audiolibro', castellano['ficha'])
        book = libro()
        self.assertIn('audiolibro_ajeno', audit.apply_ficha(book, frances))
        self.assertEqual((book['formatos_compra'], book['asin_ajenos'], 'narradores' in book, 'duracion_audiolibro_min' in book), ([], ['B0AUDIO001'], False, False))

    def test_validacion_y_conservacion(self):
        self.assertIn('narradores', CAMPOS_LIBRO_FICHA)
        self.assertIn('duracion_audiolibro_min', CAMPOS_LIBRO_FICHA)
        self.assertEqual(campos_invalidos({'narradores': [], 'duracion_audiolibro_min': 0}),
                         ['narradores inválido', 'duracion_audiolibro_min inválido'])
