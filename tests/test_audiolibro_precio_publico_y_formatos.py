"""Precio público del audiolibro y búsqueda de la otra edición en papel (16/12/2026, David).

Caso de control: «Días en blanco: Poesía Completa» (isbn-9788401043116, José Luis Sampedro, Plaza & Janés).
  a) Audiolibro a 10,84 € en la web y a 15,48 € en Amazon («-30 % para suscriptores»): Creators da como precio el de socio
     de Audible y como savingBasis el público. Clase: cualquier audiolibro cuyo precio sea el de socio (70 % de su
     referencia). 437 de 857 audiolibros publicados lo tenían. Entrada: select_offers; reparador: reparar_en_origen
     (misma función de detección que el contrato test_market_published_offer_chronology).
  b) Tapa blanda sí, tapa dura no: un libro con Kindle y audiolibro ya no entraba nunca en la búsqueda de formatos
     (discovery_reason devolvía None con los dos digitales), así que la otra edición en papel no se buscaba jamás
     (681 libros con ambos digitales y un solo papel). Clase: cualquier formato de los cuatro que falte.
Sin llamadas a Amazon.
"""
import glob
import json
import re
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_amazon_market as m  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
import reading_quarantine  # noqa: E402

build = reading_quarantine.build  # build-reading-catalogue.py ya cargado
NOW = datetime(2026, 12, 16, 3, tzinfo=timezone.utc)
HOY = date(2026, 12, 16)
TAG = 'contrato-21'


def libro(**extra):
    return {'id': 'isbn-9788401043116', 'estado': 'publicado', 'isbn13': '9788401043116',
            'titulo': 'Días en blanco: Poesía Completa', 'autores': ['José Luis Sampedro'],
            'formato_edicion': 'tapa-blanda', 'precios_amazon_revision': '2026-12-13', **extra}


def oferta(formato, centimos, referencia=None, asin='8401043115'):
    o = {'formato': formato, 'fecha_verificacion': '2026-12-13', 'precio_centimos': centimos,
         'url': f'https://www.amazon.es/dp/{asin}?tag={TAG}'}
    if referencia:
        o['precio_referencia_centimos'] = referencia
    return o


def respuesta_audio(precio, base):
    """getItems de Creators para el audiolibro: el precio es el de socio y savingBasis el público."""
    return {'itemsResult': {'items': [{'asin': 'B0857366VC', 'itemInfo': {
        'title': {'displayValue': 'Días en blanco: Poesía Completa'},
        'byLineInfo': {'contributors': [{'name': 'José Luis Sampedro', 'role': 'Autor'}]},
        'contentInfo': {'languages': {'displayValues': [{'displayValue': 'Español', 'type': 'Publicado'}]}},
        'classifications': {'binding': {'displayValue': 'Audible Audiolibro'}}},
        'offersV2': {'listings': [{'condition': {'value': 'New'}, 'availability': {'type': 'IN_STOCK'},
                                   'price': {'money': {'amount': precio, 'currency': 'EUR'},
                                             'savingBasis': {'money': {'amount': base, 'currency': 'EUR'}}}}]}}]}}


class PrecioDeSocioEnLaEntrada(unittest.TestCase):
    def test_creators_da_el_precio_de_socio_y_se_publica_el_publico(self):
        book = libro(formatos_compra=[oferta('audiolibro', 1548, asin='B0857366VC')])
        ofertas = m.select_offers(book, respuesta_audio(10.84, 15.48), TAG, NOW)
        self.assertEqual([(o['formato'], o['precio_centimos']) for o in ofertas], [('audiolibro', 1548)])
        self.assertNotIn('precio_referencia_centimos', ofertas[0])

    def test_una_rebaja_real_del_audiolibro_y_el_papel_no_se_tocan(self):
        book = libro(formatos_compra=[oferta('audiolibro', 1548, asin='B0857366VC')])
        rebaja = m.select_offers(book, respuesta_audio(11.00, 15.48), TAG, NOW)[0]  # 29 %: no es el de socio
        self.assertEqual((rebaja['precio_centimos'], rebaja['precio_referencia_centimos']), (1100, 1548))
        for formato in ('tapa-blanda', 'ebook'):
            self.assertFalse(m.precio_de_socio_audible(formato, 1084, 1548), formato)
        self.assertFalse(m.precio_de_socio_audible('audiolibro', 1548, None))

    def test_detector_cubre_los_redondeos_reales(self):
        # Razones medidas en los 857 audiolibros del catálogo: 0,700 (396), 0,699 (12), 0,698, 0,697, 0,696, 0,695…
        for precio, base in ((1084, 1548), (699, 999), (1394, 1992), (2099, 2999), (1049, 1499)):
            self.assertTrue(m.precio_de_socio_audible('audiolibro', precio, base), (precio, base))


class PrecioDeSocioEnElReparador(unittest.TestCase):
    def test_reparar_sustituye_el_precio_de_socio_por_el_publico(self):
        book = libro(formatos_compra=[oferta('tapa-blanda', 2270, 2390), oferta('audiolibro', 1084, 1548, 'B0857366VC')])
        self.assertIn('precio de socio', origen.detecta_precios(book, HOY))
        self.assertEqual(origen.reparar([book]).get('precios'), 1)
        audio = next(o for o in book['formatos_compra'] if o['formato'] == 'audiolibro')
        self.assertEqual(audio['precio_centimos'], 1548)
        self.assertNotIn('precio_referencia_centimos', audio)
        papel = next(o for o in book['formatos_compra'] if o['formato'] == 'tapa-blanda')
        self.assertEqual((papel['precio_centimos'], papel['precio_referencia_centimos']), (2270, 2390))
        self.assertIsNone(origen.detecta_precios(book, HOY))
        self.assertEqual(origen.reparar([book]), {})  # idempotente

    def test_el_catalogo_publicado_no_tiene_precios_de_socio(self):
        malos = []
        for ruta in sorted(glob.glob(str(ROOT / 'data/reading-catalogue/libros/*.json'))):
            datos = json.load(open(ruta, encoding='utf8'))
            for b in datos if isinstance(datos, list) else datos.get('libros', []):
                for o in b.get('formatos_compra') or []:
                    if m.precio_de_socio_audible(o.get('formato'), o.get('precio_centimos'), o.get('precio_referencia_centimos')):
                        malos.append(b['id'])
        self.assertEqual(malos[:5], [], f'{len(malos)} audiolibros con precio de socio')


class OtraEdicionEnPapel(unittest.TestCase):
    def test_con_kindle_y_audiolibro_se_busca_la_otra_tapa(self):
        book = libro(formatos_amazon_buscados='2026-12-13',
                     formatos_compra=[oferta('tapa-blanda', 2270), oferta('ebook', 949, asin='B0846SMQK8'),
                                      oferta('audiolibro', 1548, asin='B0857366VC')])
        self.assertEqual(m.discovery_reason(book, NOW), 'metodo')
        book['formatos_amazon_buscados'] = '2026-12-16'
        self.assertIsNone(m.discovery_reason(book, NOW))  # buscado hoy con el método vigente

    def test_con_los_cuatro_formatos_no_hay_nada_que_buscar(self):
        book = libro(formatos_amazon_buscados='2026-12-13',
                     formatos_compra=[oferta('tapa-blanda', 2270), oferta('tapa-dura', 2900, asin='8401043999'),
                                      oferta('ebook', 949, asin='B0846SMQK8'), oferta('audiolibro', 1548, asin='B0857366VC')])
        self.assertIsNone(m.discovery_reason(book, NOW))


class CajaDeFormatos(unittest.TestCase):
    def test_tapa_blanda_y_tapa_dura_salen_las_dos_con_su_precio_y_enlace(self):
        book = libro(formatos_compra=[oferta('tapa-blanda', 2270), oferta('tapa-dura', 2900, asin='8401043999'),
                                      oferta('ebook', 949, asin='B0846SMQK8')], amazon_busqueda_isbn=f'https://www.amazon.es/s?k=9788401043116&tag={TAG}')
        for compacta in (False, True):
            caja = build.format_box(book, compact=compacta, anchor='2026-12-16')
            self.assertEqual(re.findall(r'data-purchase-format="(tapa-[a-z]+)"', caja), ['tapa-dura', 'tapa-blanda'], compacta)
            self.assertIn('29,00 €', caja)
            self.assertIn('22,70 €', caja)

    def test_con_una_sola_edicion_sale_una(self):
        book = libro(formatos_compra=[oferta('tapa-blanda', 2270)])
        caja = build.format_box(book, anchor='2026-12-16')
        self.assertEqual(re.findall(r'data-purchase-format="(tapa-[a-z]+)"', caja), ['tapa-blanda'])


class EtiquetaDeAfiliado(unittest.TestCase):
    def test_los_enlaces_de_la_caja_llevan_la_etiqueta_en_papel_kindle_audio_y_pruebas(self):
        etiqueta = json.load(open(ROOT / 'data/reading-intake-config.json', encoding='utf8'))['amazon_partner_tag']
        revisados = 0
        for ruta in sorted(glob.glob(str(ROOT / 'data/reading-catalogue/libros/*.json')))[::4]:
            datos = json.load(open(ruta, encoding='utf8'))
            for b in datos if isinstance(datos, list) else datos.get('libros', []):
                if b.get('estado') != 'publicado':
                    continue
                for compacta in (False, True):
                    for url in re.findall(r'href="(https://www\.amazon\.es[^"]*)"', build.format_box(b, compact=compacta, anchor='2026-12-16')):
                        self.assertEqual(parse_qs(urlsplit(url.replace('&amp;', '&')).query).get('tag'), [etiqueta], (b['id'], url))
                        revisados += 1
        self.assertGreater(revisados, 1000)


if __name__ == '__main__':
    unittest.main()
