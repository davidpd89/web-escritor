"""Lector de páginas de autor de Amazon (scripts/amazon_autores.py), con una página sintética de la misma forma."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import amazon_autores as aa  # noqa: E402


def producto(asin, titulo, formato, **extra):
    p = {'asin': asin, 'title': {'displayString': titulo},
         'bindingInformation': {'binding': {'displayString': formato, 'symbol': formato}},
         'customerReviewsSummary': {'rating': {'value': 4.5}, 'count': {'value': 1200}},
         'marketplaceOfferSummary': {'newOfferSummary': {'minPrice': {'amount': 11.35, 'currencyCode': 'EUR'}}},
         'productImages': {'images': [{'hiRes': {'url': f'https://m.media-amazon.com/images/I/{asin}.jpg'}}]}}
    p.update(extra)
    return p


def pagina(bio=('Autora de prueba.', 'Vive en Madrid &amp; escribe.'), foto=True, productos=None):
    productos = productos if productos is not None else [
        producto('8400000005', 'Saga 1', 'mass_market',
                 bookSeriesInfo={'position': 1, 'total': 3, 'seriesTitle': 'Saga'},
                 bestSellers={'badges': [{'type': 'TOP_SELLER', 'rank': 2,
                                          'viewOnAmazon': {'url': '/gp/bestsellers/books/902502031/ref=x',
                                                           'data': {'displayString': 'Fantasía'}}}]},
                 mediaMatrix={'items': [
                     {'product': '/marketplaces/X/products/8400000005', 'binding': {'symbol': 'mass_market'}},
                     {'product': '/marketplaces/X/products/B0AAAAAAAA', 'binding': {'symbol': 'kindle_edition'}}]}),
        producto('B0AAAAAAAA', 'Saga 1', 'kindle_edition')]
    tiles = [{'type': 'aboutAuthor', 'content': {'biography': list(bio)}},
             {'type': 'mostPopularBook', 'content': {'totalResultCount': 40, 'products': productos}}]
    meta = ('<meta property="og:image" content="https://m.media-amazon.com/images/S/amzn-author-media-prod/abc.jpg">'
            if foto else '')
    resumen = json.dumps({'products': productos[:1]})  # bloque corto de cabecera: gana el más largo
    return (f'<html><head>{meta}</head><body><script>{resumen}</script>'
            f'<script>{{"authorName":"Autora Prueba","tiles":{json.dumps(tiles)}}}</script></body></html>')


class Extraer(unittest.TestCase):
    def test_bio_foto_y_libros(self):
        d = aa.extraer(pagina())
        self.assertEqual(d['biografia'], 'Autora de prueba.\n\nVive en Madrid & escribe.')
        self.assertTrue(d['foto'].endswith('/abc.jpg'))
        self.assertEqual(d['nombre'], 'Autora Prueba')
        self.assertEqual(d['total_libros'], 40)
        self.assertEqual([l['asin'] for l in d['libros']], ['8400000005', 'B0AAAAAAAA'])
        bolsillo = d['libros'][0]
        self.assertEqual(bolsillo['isbn13'], '9788400000004')
        self.assertEqual(bolsillo['formato'], 'mass_market')
        self.assertEqual(bolsillo['precio'], 1135)
        self.assertEqual(bolsillo['serie'], {'titulo': 'Saga', 'numero': 1, 'total': 3})
        self.assertEqual(bolsillo['mas_vendido'], {'puesto': 2, 'categoria': 'Fantasía', 'nodo': '902502031'})
        self.assertEqual(bolsillo['formatos'], {'mass_market': '8400000005', 'kindle_edition': 'B0AAAAAAAA'})
        self.assertEqual((bolsillo['valoracion'], bolsillo['opiniones']), (4.5, 1200))
        self.assertNotIn('isbn13', d['libros'][1])  # un B0… no es ISBN

    def test_captcha_y_pagina_ajena(self):
        self.assertEqual(aa.extraer('<form action="/errors/validateCaptcha">'), {'captcha': True})
        self.assertEqual(aa.extraer('<html>otra cosa</html>'), {})

    def test_sin_foto_de_autor_ni_bio(self):
        d = aa.extraer(pagina(bio=(), foto=False).replace('amzn-author-media', 'x'))
        self.assertNotIn('foto', d)
        self.assertNotIn('biografia', d)
        self.assertEqual(len(d['libros']), 2)


class Cola(unittest.TestCase):
    def test_nuevos_primero_luego_vencidos_por_antiguedad(self):
        almacen = {'B': {'leido': '2026-10-01'}, 'C': {'leido': '2026-12-20'}, 'D': {'leido': '2026-09-01'}}
        self.assertEqual(aa.pendientes(['A', 'B', 'C', 'D', 'E'], almacen, '2026-12-21'), ['A', 'E', 'D', 'B'])

    def test_ids_validos_sin_repetir(self):
        texto = json.dumps({'autores': [{'amazon_autor_id': 'B001H6V7I0'}, {'amazon_autor_id': 'malo'}, {},
                                        {'amazon_autor_id': 'B001H6V7I0'}, {'amazon_autor_id': 'B000APZGGS'}]})
        self.assertEqual(aa.ids_de_autores(texto), ['B001H6V7I0', 'B000APZGGS'])
        self.assertEqual(aa.ids_de_autores('no json'), [])

    def test_fusionar_gana_lo_mas_reciente(self):
        viejo = {'A': {'leido': '2026-12-01', 'x': 1}, 'B': {'leido': '2026-12-20', 'x': 2}}
        nuevo = {'A': {'leido': '2026-12-21', 'x': 3}, 'B': {'leido': '2026-12-10', 'x': 4}}
        self.assertEqual(aa.fusionar(viejo, nuevo), {'A': {'leido': '2026-12-21', 'x': 3}, 'B': {'leido': '2026-12-20', 'x': 2}})

    def test_biografias_del_publicado(self):
        texto = json.dumps({'A': {'biografia': 'Bio'}, 'B': {'biografia': ' '}, 'C': {}})
        self.assertEqual(aa.biografias(texto), {'A': 'Bio'})
        self.assertEqual(aa.biografias(b''), {})


class EdgeFalso:
    def __init__(self, html):
        self.html, self.ws, self.urls = html, object(), []

    def cargar(self, url):
        self.urls.append(url)

    def evaluar(self, js):
        return self.html

    def cerrar(self):
        self.ws = None


class Turno(unittest.TestCase):
    def test_lee_guarda_y_no_repite_hasta_el_mes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(aa, 'SALIDA', Path(tmp) / 'autores.json'):
            edge = EdgeFalso(pagina())
            lector = aa.Lector(edge, pausa=(0, 0))
            lector.ids = ['B001H6V7I0']
            self.assertEqual(lector.turno('2026-12-21'), 'leido')
            self.assertEqual(edge.urls, ['https://www.amazon.es/stores/author/B001H6V7I0'])
            guardado = json.loads((Path(tmp) / 'autores.json').read_text(encoding='utf-8'))
            self.assertEqual(guardado['B001H6V7I0']['leido'], '2026-12-21')
            self.assertEqual(len(guardado['B001H6V7I0']['libros']), 2)
            self.assertFalse(lector.pendiente('2026-12-22'))
            self.assertTrue(lector.pendiente('2027-01-21'))

    def test_captcha_no_marca_leido(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(aa, 'SALIDA', Path(tmp) / 'autores.json'):
            lector = aa.Lector(EdgeFalso('<form action="/errors/validateCaptcha">'), pausa=(0, 0))
            lector.ids = ['B001H6V7I0']
            self.assertEqual(lector.turno('2026-12-21'), 'captcha')
            self.assertTrue(lector.pendiente('2026-12-21'))


class Bucle(unittest.TestCase):
    def test_listado_ficha_autor_ficha(self):
        self.assertEqual(self.vueltas(SimpleNamespace(hours=1, publish_at=[])),
                         ['listado', 'ficha', 'autor', 'ficha', 'listado', 'ficha'])

    def test_sin_fichas_solo_listados_y_autores(self):
        # Segundo Edge (--sin-fichas): con libros pendientes no audita ninguna ficha; el otro Edge las lee.
        self.assertEqual(self.vueltas(SimpleNamespace(hours=1, publish_at=[], fichas=False)),
                         ['listado', 'autor', 'listado', 'autor', 'listado', 'autor'])

    def vueltas(self, args):
        spec = importlib.util.spec_from_file_location('reading_amazon_audit_autores', ROOT / 'scripts/reading-amazon-audit.py')
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        hechos, vueltas = [], iter(range(6))
        books = [{'id': 'a', 'estado': 'publicado'}]

        def sleep(_):
            if next(vueltas, None) is None:
                raise StopIteration

        def audit_book(book, fetch, day):
            hechos.append('ficha')
            return {'estado': 'ok', 'amazon': [], 'faltan': [], 'fecha': day}

        class Falso:
            def __init__(self, nombre):
                self.nombre = nombre

            def pendiente(self, hoy):
                return True

            def turno(self, hoy):
                hechos.append(self.nombre)
                return 'sigue'

            def publicar(self, forzar=False):
                return False

            def de_ficha(self, record, hoy):
                return []

        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, 'RECORD', Path(tmp) / 'r.json'), \
                patch.object(audit, 'git', return_value='{"autores": []}'), \
                patch.object(audit.catalogue_store, 'from_git', return_value={'libros': books}), \
                patch.object(audit, 'due', return_value=books), patch.object(audit, 'audit_book', side_effect=audit_book), \
                patch.object(audit.time, 'sleep', side_effect=sleep):
            with self.assertRaises(StopIteration):
                audit.loop(args, lambda url: '', Falso('listado'), Falso('autor'))
        return hechos[:6]


if __name__ == '__main__':
    unittest.main()
