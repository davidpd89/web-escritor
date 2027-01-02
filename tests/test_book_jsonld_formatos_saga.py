"""JSON-LD Book de la ficha (H-119, H-120): workExample por formato, Offer solo con precio fiable y saga con posición.

Tres fichas sintéticas (nada del catálogo): con precio vigente, sin precio fiable (antiguo o ausente) y con saga. El
bloque ld+json tiene que parsear como JSON; el Offer lleva price, priceCurrency EUR, availability y la URL de Amazon
con la etiqueta de afiliado, y sin precio comprobado en los últimos OFFER_MAX_DAYS días no hay Offer (guías de Google
para Book y merchant listing: price y priceCurrency obligatorios, availability y url recomendados)."""
import importlib.util
import json
import re
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogue_builder_jsonld_formatos', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
TEMPLATE = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
TAG = 'tag=prueba-21'
HOY = '2026-12-20'
ISBN = '9791099990016'


def ficha(i, formatos, **extra):
    b = {'id': i, 'slug': i, 'titulo': 'Libro Sintético ' + i, 'autores': ['Autora Sintética'], 'estado': 'publicado',
         'edicion': 'Tapa blanda · Sello Sintético', 'editorial': 'Sello Sintético', 'formato_edicion': 'tapa-blanda',
         'fecha_publicacion': '2020-03-01', 'fecha_actualizacion': HOY, 'idioma': 'es', 'isbn13': ISBN,
         'descripcion_breve': 'Descripción sintética. ' * 4, 'portada_local': f'/assets/reading-covers/{i}.webp',
         'portada_ancho': 120, 'portada_alto': 180, 'numero_paginas': 200, 'formatos_compra': formatos}
    b.update(extra)
    return b


def formato(fmt, n, price=None, checked=HOY, **extra):
    o = {'formato': fmt, 'url': f'https://www.amazon.es/dp/B0SINT{n:04d}?{TAG}', 'fecha_verificacion': checked, **extra}
    if price:
        o['precio_centimos'] = price
    return o


def book_node(html):
    """Book de primer nivel del primer ld+json; el bloque entero tiene que ser JSON válido."""
    blocks = re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', html)
    graphs = [json.loads(x) for x in blocks]  # falla el test si algún bloque no parsea
    return next(n for n in graphs[0]['@graph'] if n['@type'] in ('Book', ['Book', 'Product']))


def render(b, authors=()):
    data = {'libros': [b], 'libro_categorias': [], 'categorias': []}
    with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda: list(authors)):
        return builder.render_book(data, b, TEMPLATE)


class JsonLdFormatosTest(unittest.TestCase):
    def setUp(self):
        builder.WORK_EDITIONS.clear()
        builder.WORK_OF.clear()
        builder.AUTHOR_TEXTS.clear()

    tearDown = setUp

    def test_con_precio_workexample_por_formato_y_offer(self):
        b = ficha('con-precio', [formato(f, n, p, disponibilidad='InStock')
                                 for f, n, p in (('tapa-blanda', 1, 1895), ('ebook', 2, 999), ('audiolibro', 3, 2100))])
        node = book_node(render(b))
        examples = node['workExample']
        self.assertEqual([e['bookFormat'].rsplit('/', 1)[1] for e in examples], ['Paperback', 'EBook', 'AudiobookFormat'])
        self.assertEqual(examples[0]['isbn'], ISBN)  # el ISBN es el de la edición: solo en su formato
        self.assertNotIn('isbn', examples[1])
        for e, price in zip(examples, ('18.95', '9.99', '21.00')):
            offer = e['offers']
            self.assertEqual((offer['@type'], offer['price'], offer['priceCurrency']), ('Offer', price, 'EUR'))
            self.assertEqual(offer['availability'], 'https://schema.org/InStock')
            self.assertTrue(offer['url'].startswith('https://www.amazon.es/') and TAG in offer['url'], offer['url'])
            self.assertNotIn('@id', e)
            self.assertNotIn('name', e)
        self.assertEqual(node['offers']['availability'], 'https://schema.org/InStock')
        self.assertEqual(node['offers']['price'], '18.95')

    def test_sin_precio_fiable_no_hay_offer(self):
        viejo = '2026-12-01'  # más de OFFER_MAX_DAYS días antes de HOY
        b = ficha('sin-precio', [formato('tapa-blanda', 4), formato('ebook', 5, 999, checked=viejo),
                                 dict(formato('audiolibro', 6, 1500), url='https://www.amazon.es/dp/B0SINT0006')])
        node = book_node(render(b))
        self.assertNotIn('offers', node)
        examples = node['workExample']
        self.assertEqual(len(examples), 3)
        for e in examples:
            self.assertNotIn('offers', e)  # sin precio, precio antiguo o sin etiqueta de afiliado

    def test_un_solo_formato_no_repite_workexample(self):
        node = book_node(render(ficha('uno', [formato('tapa-blanda', 7, 1500)])))
        self.assertNotIn('workExample', node)
        self.assertIn('offers', node)

    def test_preventa_es_preorder(self):
        b = ficha('preventa', [formato('tapa-blanda', 8, 2000, disponibilidad='PreOrder'),
                               formato('ebook', 9, 1000, disponibilidad='PreOrder')], fecha_publicacion='2027-02-01')
        node = book_node(render(b))
        self.assertEqual({e['offers']['availability'] for e in node['workExample']}, {'https://schema.org/PreOrder'})

    def test_la_disponibilidad_no_se_deduce_de_la_fecha(self):
        for fecha in ('2020-03-01', '2027-02-01'):  # publicado y por publicar: sin dato de Amazon no se afirma nada
            node = book_node(render(ficha('callada', [formato('tapa-blanda', 8, 2000)], fecha_publicacion=fecha)))
            self.assertEqual(node['offers']['price'], '20.00')
            self.assertNotIn('availability', node['offers'])

    def test_una_preventa_leida_antes_de_salir_el_libro_ya_no_se_afirma(self):
        node = book_node(render(ficha('salio', [formato('tapa-blanda', 8, 2000, disponibilidad='PreOrder')], fecha_publicacion=HOY)))
        self.assertNotIn('availability', node['offers'])

    def test_el_precio_de_otra_edicion_no_se_declara_bajo_este_isbn(self):
        otra_tapa = dict(formato('tapa-blanda', 1, 1500), url=f'https://www.amazon.es/dp/8400000001?{TAG}')
        for nombre, formatos in (('dura-kindle', [formato('ebook', 2, 999)]), ('otro-impreso', [otra_tapa])):
            html = render(ficha(nombre, formatos, **({'formato_edicion': 'tapa-dura'} if nombre == 'dura-kindle' else {})))
            self.assertNotIn('offers', book_node(html), nombre)
            self.assertEqual(book_node(html)['@type'], 'Book', nombre)  # un Product sin oferta es inválido
            self.assertIn('9,99' if nombre == 'dura-kindle' else '15,00', html)  # el botón sigue con su precio

    def test_la_oferta_es_la_de_su_edicion_aunque_el_boton_lleve_a_otra(self):
        node = book_node(render(ficha('varias', [formato('ebook', 2, 999), formato('tapa-blanda', 1, 1895)])))
        self.assertEqual(node['offers']['price'], '18.95')
        self.assertIn('B0SINT0001', node['offers']['url'])

    def test_saga_propia_con_posicion(self):
        builder.AUTHOR_TEXTS['autora'] = {'sagas': [{'nombre': 'Saga Sintética', 'libros': ['Libro Sintético cero', 'Libro Sintético saga']}]}
        node = book_node(render(ficha('saga', []), authors=[{'nombre': 'Autora Sintética', 'slug': 'autora'}]))
        self.assertEqual(node['isPartOf']['@type'], 'BookSeries')
        self.assertEqual(node['isPartOf']['name'], 'Saga Sintética')
        self.assertEqual(node['position'], 2)

    def test_saga_de_amazon_con_y_sin_numero(self):
        node = book_node(render(ficha('amazon', [], saga_amazon={'nombre': 'Serie Amazon', 'numero': 3, 'total': 5})))
        self.assertEqual((node['isPartOf']['name'], node['position']), ('Amazon', 3))
        node = book_node(render(ficha('amazon-sin', [], saga_amazon={'nombre': 'Serie Amazon'})))
        self.assertEqual(node['isPartOf']['name'], 'Amazon')
        self.assertNotIn('position', node)

    def test_sin_saga_no_hay_ispartof(self):
        node = book_node(render(ficha('suelta', [])))
        self.assertNotIn('isPartOf', node)
        self.assertNotIn('position', node)

    def test_la_ficha_que_entra_en_la_saga_por_su_titulo_se_pinta(self):
        """25/12/2026: 17 fichas sin `saga_amazon` ocuparon su hueco de la saga por el título (#3056) y el despliegue cayó
        con KeyError. Se pinta la ficha entera: la prueba de build_amazon_sagas pasaba con el fallo dentro."""
        def tomo(n, con_saga=True):
            extra = {'saga_amazon': {'nombre': 'Faro', 'numero': n}} if con_saga else {}
            return ficha(f'faro-{n}', [], titulo=f'Faro {n}', isbn13=f'97910999900{n}0', **extra)
        books = [tomo(1), tomo(2, con_saga=False), tomo(3), tomo(4)]
        data = {'libros': books, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda: []):
            self.assertIsNotNone(builder.saga_page_of(data, books[1]), 'el tomo sin serie entra por el título')
            htmls = [builder.render_book(data, b, TEMPLATE) for b in books]
        self.assertNotIn('isPartOf', book_node(htmls[1]))
        self.assertIn('/recomendaciones/sagas/faro/', htmls[1])
        self.assertTrue(book_node(htmls[0])['isPartOf']['url'].endswith('/recomendaciones/sagas/faro/'))


if __name__ == '__main__':
    unittest.main()
