"""Portada propia de Kindle y de audiolibro (David, 21/12: sin carrusel; al filtrar por ese formato la tarjeta enseña
la portada de ese formato y, si no la hay, la general). Fixtures sintéticos, sin red ni Amazon.

Contrato: el lector de fichas y el de listados guardan por formato la portada de su ASIN (`portadas_formato` del
registro); la carga la descarga por el mismo camino que la general y la deja en `libro.portadas_formato`; la tarjeta
la lleva en data-cover-<formato> y reading-catalogue.js solo cambia la imagen en la vista de ese formato.
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_listados_aplicar as listados  # noqa: E402
import reading_amazon_market as market  # noqa: E402
import reading_cover_store as store  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_catalogue_portadas_formato', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

IMG = 'https://m.media-amazon.com/images/I/{}.jpg'


def ficha(portada=None, captcha=False):
    datos = {'portada': portada, 'captcha': captcha, 'formatos': []}
    return f'<html><script type="application/json" id="edge-extract">{json.dumps(datos)}</script></html>'


class LectorDeFichas(unittest.TestCase):
    def test_lee_la_portada_de_cada_formato_en_su_ficha(self):
        pedidas = []
        paginas = {'https://www.amazon.es/dp/BKINDLE001': ficha('KindleImg1'),
                   'https://www.amazon.es/dp/BAUDIO0001': ficha('AudioImg1')}

        def fetch(url):
            pedidas.append(url)
            return paginas[url]
        amazon = {'tapa-blanda': '8400000001', 'ebook': 'BKINDLE001', 'audiolibro': 'BAUDIO0001'}
        got = market.format_covers({}, amazon, '8400000001', ficha('PapelImg1'), fetch)
        self.assertEqual(got, {'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('KindleImg1')},
                               'audiolibro': {'asin': 'BAUDIO0001', 'url': IMG.format('AudioImg1')}})
        self.assertEqual(len(pedidas), 2)

    def test_la_ficha_abierta_no_se_pide_otra_vez_y_lo_leido_no_se_relee(self):
        book = {'portadas_formato': {'audiolibro': {'asin': 'BAUDIO0001'}}}
        amazon = {'ebook': 'BKINDLE001', 'audiolibro': 'BAUDIO0001'}

        def fetch(url):
            raise AssertionError('no debe pedir nada: ' + url)
        got = market.format_covers(book, amazon, 'BKINDLE001', ficha('KindleImg1'), fetch)
        self.assertEqual(got, {'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('KindleImg1')}})

    def test_captcha_corta_sin_inventar_portada(self):
        amazon = {'tapa-blanda': '8400000001', 'ebook': 'BKINDLE001', 'audiolibro': 'BAUDIO0001'}
        got = market.format_covers({}, amazon, '8400000001', ficha('PapelImg1'), lambda url: ficha(captcha=True))
        self.assertEqual(got, {})

    def test_ficha_sin_imagen_queda_como_leida_sin_url(self):
        got = market.format_covers({}, {'ebook': 'BKINDLE001'}, '8400000001', ficha(), lambda url: ficha())
        self.assertEqual(got, {'ebook': {'asin': 'BKINDLE001', 'url': None}})

    def test_el_extractor_lee_la_imagen_principal(self):
        js = (ROOT / 'scripts/amazon_edge_extraer.js').read_text(encoding='utf-8')
        self.assertIn("portada: ((q('#landingImage, #ebooksImgBlkFront, #imgBlkFront, #main-image')", js)


class LectorDeListados(unittest.TestCase):
    def fila(self, asin):
        return {'asin': asin, 'visto': '2026-12-20', 'imagen': 'TarjetaImg1',
                'formatos': [{'asin': '8400000001', 'nombre': 'Tapa blanda'}, {'asin': 'BKINDLE001', 'nombre': 'Versión Kindle'}]}

    def test_tarjeta_del_kindle_es_la_portada_del_kindle(self):
        rec = listados.registro(self.fila('BKINDLE001'))
        self.assertEqual(rec['portadas_formato'], {'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('TarjetaImg1')}})

    def test_tarjeta_del_papel_no_da_portada_de_formato(self):
        self.assertNotIn('portadas_formato', listados.registro(self.fila('8400000001')))

    def test_la_ficha_manda_al_unir(self):
        listado = listados.registro(self.fila('BKINDLE001'))
        ficha_ok = {'estado': 'ok', 'fecha': '2026-12-21', 'amazon': {}, 'ficha': {},
                    'portadas_formato': {'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('FichaImg1')}}}
        junto = listados.unir(ficha_ok, listado)
        self.assertEqual(junto['portadas_formato']['ebook']['url'], IMG.format('FichaImg1'))


class Carga(unittest.TestCase):
    def setUp(self):
        saved = os.environ.pop(store.STORE_DIR_ENV, None)
        self.addCleanup(lambda: os.environ.__setitem__(store.STORE_DIR_ENV, saved) if saved else None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = {'id': 'libro', 'portada_local': '/assets/reading-covers/isbn-9781234567897.webp',
                     'portada_fuente_url': IMG.format('PapelImg1'), 'portada_sustituida': True}
        self.bajadas = []

    def fetch_bytes(self, url):
        self.bajadas.append(url)
        if 'Rota' in url:
            raise OSError('404')
        return url.encode()

    @staticmethod
    def convert(raw):
        return b'grande-' + raw, b'mini-' + raw, (500, 800)

    def aplicar(self, portadas):
        return market.apply_format_covers(self.book, {'portadas_formato': portadas}, self.root, self.fetch_bytes, self.convert, '2026-12-23')

    def test_guarda_la_portada_del_formato_con_su_miniatura(self):
        n = self.aplicar({'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('KindleImg1')}})
        self.assertEqual(n, 1)
        own = self.book['portadas_formato']['ebook']
        self.assertRegex(own['portada_local'], r'^/assets/reading-covers/isbn-9781234567897-ebook-v[0-9a-f]{8}\.webp$')
        self.assertEqual((own['ancho'], own['alto'], own['asin']), (500, 800, 'BKINDLE001'))
        self.assertTrue((self.root / own['portada_local'].lstrip('/')).is_file())
        self.assertTrue((self.root / own['portada_local'].lstrip('/').replace('.webp', '-320.webp')).is_file())
        # Segunda carga con lo mismo: no descarga otra vez.
        self.assertEqual(self.aplicar({'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('KindleImg1')}}), 0)
        self.assertEqual(len(self.bajadas), 1)

    def test_misma_imagen_que_la_general_no_se_duplica(self):
        self.assertEqual(self.aplicar({'audiolibro': {'asin': 'BAUDIO0001', 'url': IMG.format('PapelImg1')}}), 0)
        self.assertEqual(self.book['portadas_formato'], {'audiolibro': {'asin': 'BAUDIO0001'}})
        self.assertEqual(self.bajadas, [])

    def test_descarga_fallida_se_reintenta(self):
        self.assertEqual(self.aplicar({'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('Rota1')}}), 0)
        self.assertNotIn('portadas_formato', self.book)

    def test_lectura_sin_imagen_no_borra_la_que_ya_hay(self):
        self.aplicar({'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('KindleImg1')}})
        antes = dict(self.book['portadas_formato']['ebook'])
        self.aplicar({'ebook': {'asin': 'BKINDLE001', 'url': None}})
        self.assertEqual(self.book['portadas_formato']['ebook'], antes)

    def test_portada_provisional_no_recibe_portada_de_formato(self):
        self.book = {'id': 'libro', 'portada_local': '/assets/reading-covers/x.webp', 'autorizacion_o_base_uso': 'Portada tipográfica propia'}
        self.assertTrue(market.generated_cover(self.book))
        self.assertEqual(self.aplicar({'ebook': {'asin': 'BKINDLE001', 'url': IMG.format('KindleImg1')}}), 0)

    def test_en_paralelo_da_lo_mismo_y_una_caida_no_para_el_resto(self):
        spec = importlib.util.spec_from_file_location('audit_portadas', ROOT / 'scripts/reading-amazon-audit.py')
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        libros = []
        for i in range(130):  # más de dos tandas
            url = IMG.format('Rota1' if i == 7 else f'KindleImg{i}')
            libros.append((dict(self.book, id=f'libro-{i}', portada_local=f'/assets/reading-covers/isbn-{i}.webp'),
                           {'fecha': '2026-12-25', 'portadas_formato': {'ebook': {'asin': f'B{i:09}', 'url': url}}}))
        self.assertEqual(audit.portadas_de_formato(libros, self.root, self.fetch_bytes, self.convert), 129)
        self.assertNotIn('portadas_formato', libros[7][0])
        self.assertTrue((self.root / libros[129][0]['portadas_formato']['ebook']['portada_local'].lstrip('/')).is_file())
        self.assertEqual(audit.portadas_de_formato(libros, self.root, self.fetch_bytes, self.convert), 0)
        self.assertEqual(len(self.bajadas), 131)  # la segunda vez solo reintenta la caída


class Web(unittest.TestCase):
    def test_la_tarjeta_lleva_la_portada_de_cada_formato(self):
        b = {'portadas_formato': {'ebook': {'asin': 'B1', 'portada_local': '/assets/reading-covers/isbn-1-ebook-v0000abcd.webp', 'ancho': 500, 'alto': 800},
                                  'audiolibro': {'asin': 'B2'}}}
        attrs = build.format_cover_attrs(b)
        self.assertIn('data-cover-ebook="/assets/reading-covers/isbn-1-ebook-v0000abcd.webp"', attrs)
        self.assertIn('data-cover-ebook-srcset="/assets/reading-covers/isbn-1-ebook-v0000abcd-320.webp 320w, /assets/reading-covers/isbn-1-ebook-v0000abcd.webp 500w"', attrs)
        self.assertIn('data-cover-ebook-size="500 800"', attrs)
        self.assertNotIn('audiolibro', attrs)  # sin portada propia: la general
        self.assertEqual(build.format_cover_attrs({}), '')

    def test_el_js_solo_cambia_la_imagen_en_la_vista_del_formato(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        cuerpo = js[js.index('const modeCards ='):js.index('const formatDiscounts =')]
        self.assertIn("img[data-cover-' + mode + ']", cuerpo)
        self.assertIn("keep(own.closest('.catalogue-card__cover'), true)", cuerpo)  # al salir de la vista se restaura
        # Ningún elemento ni clase nueva: solo src, srcset y medidas de la imagen.
        trozo = cuerpo[cuerpo.index('const own ='):cuerpo.index('const cell =')]
        self.assertNotIn('createElement', trozo)
        self.assertNotIn('classList', trozo)


if __name__ == '__main__':
    unittest.main()
