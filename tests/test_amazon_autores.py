"""Lector de páginas de autor de Amazon (scripts/amazon_autores.py), con una página sintética de la misma forma."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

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

    def test_foto_fuera_de_author_media(self):
        """25/12: Lisa Kleypas y otros muchos tienen la foto en images/I; se tiraba por la dirección."""
        def con(imagen):
            return aa.extraer(pagina().replace('https://m.media-amazon.com/images/S/amzn-author-media-prod/abc.jpg', imagen)).get('foto')
        real = 'https://m.media-amazon.com/images/I/A1b-kwyndIL.jpg'
        self.assertEqual(con(real), real)
        self.assertIsNone(con('https://m.media-amazon.com/images/I/01Kv-W2ysOL.png'))  # silueta genérica
        self.assertIsNone(con('https://m.media-amazon.com/images/I/8400000005._SY300_.jpg'))  # portada de su libro

    def test_almacen_compacto_da_las_mismas_sagas_y_libros(self):
        entero = {'B000000001': {'leido': '2026-12-25', **aa.extraer(pagina())}}
        breve = {i: aa.compacto(r) for i, r in entero.items()}
        self.assertEqual(breve['B000000001']['libros'], [{'isbns': ['9788400000004'], 'serie': {'titulo': 'Saga', 'numero': 1, 'total': 3}}])
        self.assertEqual(aa.compacto(breve['B000000001']), breve['B000000001'])
        self.assertEqual(aa.sagas_por_isbn(breve), aa.sagas_por_isbn(entero))
        por_isbn = {'9788400000004': 'uno'}
        self.assertEqual(aa.datos_catalogo(breve, por_isbn), aa.datos_catalogo(entero, por_isbn))
        self.assertEqual(json.loads(aa.en_texto(breve)), breve)

    def test_sin_foto_de_autor_ni_bio(self):
        d = aa.extraer(pagina(bio=(), foto=False).replace('amzn-author-media', 'x'))
        self.assertNotIn('foto', d)
        self.assertNotIn('biografia', d)
        self.assertEqual(len(d['libros']), 2)


class Cola(unittest.TestCase):
    def test_nuevos_primero_luego_vencidos_por_antiguedad(self):
        v = {'v': aa.AUTOR_V}
        almacen = {'B': {'leido': '2026-10-01', **v}, 'C': {'leido': '2026-12-20', **v}, 'D': {'leido': '2026-09-01', **v},
                   'F': {'leido': '2026-12-20'}}  # F, leído ayer con el extractor anterior: otra vez, detrás de los nuevos
        self.assertEqual(aa.pendientes(['A', 'B', 'C', 'D', 'E', 'F'], almacen, '2026-12-21'), ['A', 'E', 'F', 'D', 'B'])

    def test_ids_validos_sin_repetir(self):
        texto = json.dumps({'autores': [{'amazon_autor_id': 'B001H6V7I0'}, {'amazon_autor_id': 'malo'}, {},
                                        {'amazon_autor_id': 'B001H6V7I0'}, {'amazon_autor_id': 'B000APZGGS'}]})
        self.assertEqual(aa.ids_de_autores(texto), ['B001H6V7I0', 'B000APZGGS'])
        self.assertEqual(aa.ids_de_autores('no json'), [])

    def test_los_de_mas_libros_se_leen_primero(self):
        texto = json.dumps({'autores': [{'nombre': 'Ana', 'amazon_autor_id': 'B000000001'},
                                        {'nombre': 'Beto', 'amazon_autor_id': 'B000000002'},
                                        {'nombre': 'Caro', 'amazon_autor_id': 'B000000003'}]})
        self.assertEqual(aa.ids_de_autores(texto, {'Beto': 20, 'Caro': 3}), ['B000000002', 'B000000003', 'B000000001'])
        self.assertEqual(aa.ids_de_autores(texto, {}), ['B000000001', 'B000000002', 'B000000003'])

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
            self.assertEqual([x['isbns'] for x in guardado['B001H6V7I0']['libros']], [['9788400000004']])
            self.assertFalse(lector.pendiente('2026-12-22'))
            self.assertTrue(lector.pendiente('2027-01-21'))

    def tanda(self, paginas, turnos=1):
        with tempfile.TemporaryDirectory() as tmp, patch.object(aa, 'SALIDA', Path(tmp) / 'autores.json'):
            pedidas = []

            def varias(urls):
                pedidas.append([u[-10:] for u in urls])
                return {u: paginas[u[-10:]] for u in urls}
            lector = aa.Lector(None, ligero=SimpleNamespace(varias=varias))
            lector.ids = list(paginas)
            for _ in range(turnos):
                lector.turno('2026-12-25')
            return lector, pedidas

    def test_lee_en_tandas_y_lo_que_falla_vuelve_tres_veces(self):
        lector, pedidas = self.tanda({'B000000001': pagina(), 'B000000002': OSError('red'),
                                      'B000000003': HTTPError('u', 404, 'no', None, None)}, turnos=5)
        self.assertEqual(pedidas, [['B000000001', 'B000000002', 'B000000003'], ['B000000002'], ['B000000002']])
        self.assertEqual(sorted(i for i, r in lector.almacen.items() if r.get('leido')), ['B000000001', 'B000000003'])
        self.assertFalse(lector.pendiente('2026-12-25'))

    def test_un_freno_de_amazon_para_a_los_autores_media_hora(self):
        for freno in ('<form action="/errors/validateCaptcha">', HTTPError('u', 503, 'no', None, None)):
            lector, _ = self.tanda({'B000000001': freno, 'B000000002': pagina()})
            self.assertEqual(lector.almacen, {})
            self.assertFalse(lector.pendiente('2026-12-25'))
            lector.frenado = 0
            self.assertTrue(lector.pendiente('2026-12-25'))

    def test_captcha_no_marca_leido(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(aa, 'SALIDA', Path(tmp) / 'autores.json'):
            lector = aa.Lector(EdgeFalso('<form action="/errors/validateCaptcha">'), pausa=(0, 0))
            lector.ids = ['B001H6V7I0']
            self.assertEqual(lector.turno('2026-12-21'), 'captcha')
            self.assertTrue(lector.pendiente('2026-12-21'))


def tarjeta(asin, titulo, autor, ident):
    return (f'<div role="listitem" data-asin="{asin}" data-index="1" class="sg-col s-result-item" data-component-type="s-search-result">'
            f'<h2 aria-label="{titulo}" class="a-size-medium"><span>{titulo}</span></h2>'
            f'<a class="a-link-normal" href="/X-Y/e/{ident}?ref=sr_1">{autor}</a></div>')


class BuscarAutores(unittest.TestCase):
    """25/12: la ficha del libro solo enlaza la página de uno de cada tres autores; el buscador da la de muchos más."""
    LIBROS = [{'id': 'a', 'estado': 'publicado', 'isbn13': '9788400000004', 'titulo': 'El mundo sin nosotros', 'autores': ['Álan Weisman']},
              {'id': 'b', 'estado': 'publicado', 'isbn13': '9788400000011', 'titulo': 'Otro', 'autores': ['Ana Sin Página']},
              {'id': 'c', 'estado': 'publicado', 'isbn13': '9788400000028', 'titulo': 'Junto', 'autores': ['Varios autores']},
              {'id': 'd', 'estado': 'retirado', 'isbn13': '9788400000035', 'titulo': 'Fuera', 'autores': ['Zoe Mar']}]

    def lector(self, tmp, paginas):
        lector = aa.Lector(None, ligero=SimpleNamespace(varias=lambda urls: {u: paginas(u) for u in urls}))
        lector.poner_busquedas(self.LIBROS, set(), '2026-12-25')
        return lector

    def test_entra_quien_firma_un_libro_nuestro_y_el_homonimo_no(self):
        busqueda = ('<div class="s-result-list">' + tarjeta('8499999990', 'El mundo sin nosotros (Sociedad)', 'Alan Weisman', 'B000000001')
                    + tarjeta('8499999991', 'Contabilidad', 'Alan Weisman', 'B000000002')
                    + tarjeta('8499999992', 'Otro', 'Norman Gobetti', 'B000000003') + '</div>')
        with tempfile.TemporaryDirectory() as tmp, patch.object(aa, 'SALIDA', Path(tmp) / 'autores.json'), \
                patch.object(aa, 'BUSCADOS', Path(tmp) / 'buscados.json'):
            lector = self.lector(tmp, lambda u: busqueda if 'Weisman' in u else '<div class="s-result-list">nada</div>')
            self.assertEqual(len(lector.busquedas), 2)  # ni colectivos ni libros retirados
            self.assertEqual(lector.turno('2026-12-25'), 'leido')
            self.assertEqual(sorted(lector.almacen), ['B000000001', 'B000000002'])
            firmas = aa.libros_por_firma(self.LIBROS)
            self.assertEqual(aa.confirmados(lector.almacen, firmas), {aa.author_key('Alan Weisman'): 'B000000001'})
            self.assertEqual(lector.por_leer('2026-12-25'), ['B000000001', 'B000000002'])  # sus páginas, a la cola
            # el homónimo se confirma solo si su página trae un libro nuestro
            lector.almacen['B000000002'].update(leido='2026-12-25', biografia='b', libros=[{'isbns': ['9788400000004']}])
            self.assertEqual(list(aa.confirmados(lector.almacen, firmas).values()), ['B000000002'])
            otro = self.lector(tmp, lambda u: '')
            self.assertEqual(otro.busquedas, [])  # ya buscados: hasta dentro de REBUSCAR_DIAS

    def test_un_freno_devuelve_los_autores_a_la_cola(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(aa, 'SALIDA', Path(tmp) / 'autores.json'), \
                patch.object(aa, 'BUSCADOS', Path(tmp) / 'buscados.json'):
            lector = self.lector(tmp, lambda u: HTTPError(u, 503, 'no', None, None))
            antes = sorted(lector.busquedas)
            lector.turno('2026-12-25')
            self.assertEqual(sorted(lector.busquedas), antes)
            self.assertFalse(lector.pendiente('2026-12-25'))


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


class AlCatalogo(unittest.TestCase):
    """Escáner de autores → data/reading-authors.json (fila 2026-12-22-escaner-de-fichas-aprovechar-todo)."""

    BIO = 'Autora de prueba nacida en Madrid que escribe novelas de misterio.'

    def almacen(self):
        return {'B000000001': {'leido': '2026-12-20', 'biografia': self.BIO, 'total_libros': 42, 'libros': [
                    {'asin': '0000000000'},  # no está en el catálogo
                    {'asin': 'B0TAPA0001', 'formatos': {'paperback': '8400000005'}},
                    {'asin': '8400000013', 'isbn13': '9788400000014'}]},
                'B000000002': {'ficha': {'biografia': 'Biografía de la solapa del libro, bastante larga.', 'origen': 'tarjeta'}},
                'B000000003': {'leido': '2026-12-20'}}

    def test_coautores_con_la_pagina_de_otro_se_quedan_sin_ella(self):
        autores = [{'nombre': 'F. Simón', 'amazon_autor_id': 'B0GVX7RQMC', 'amazon_total_libros': 12, 'slug': 'f-simon'},
                   {'nombre': 'F. Gómez', 'amazon_autor_id': 'B0GVX7RQMC', 'amazon_total_libros': 12},
                   {'nombre': 'Mari Plata', 'amazon_autor_id': 'B0HK4LM3GC'},
                   {'nombre': 'Marian Plata', 'amazon_autor_id': 'B0HK4LM3GC'},  # misma persona, libros distintos
                   {'nombre': 'B. Hernández', 'amazon_autor_id': 'B000000001'}]
        libros = [{'estado': 'publicado', 'autores': ['F. Simón', 'F. Gómez', 'B. Hernández']},
                  {'estado': 'publicado', 'autores': ['Mari Plata']}, {'estado': 'publicado', 'autores': ['Marian Plata']}]
        self.assertEqual(aa.quitar_id_compartido(autores, libros), ['F. Simón', 'F. Gómez'])
        self.assertEqual(autores[0], {'nombre': 'F. Simón', 'slug': 'f-simon'})
        self.assertEqual([a.get('amazon_autor_id') for a in autores[2:]], ['B0HK4LM3GC', 'B0HK4LM3GC', 'B000000001'])
        self.assertEqual(aa.quitar_id_compartido(autores, libros), [])

    def test_datos_y_aplicar(self):
        por_isbn = {aa.isbn_de_asin('8400000005'): 'saga-1', '9788400000014': 'otro'}
        datos = aa.datos_catalogo(self.almacen(), por_isbn)
        self.assertEqual(datos['B000000001'], {'amazon_biografia': self.BIO, 'amazon_biografia_origen': 'pagina',
                                               'amazon_libro_popular': 'saga-1', 'amazon_libros': ['saga-1', 'otro'],
                                               'amazon_total_libros': 42, 'amazon_leido': '2026-12-20'})
        self.assertEqual(datos['B000000002']['amazon_biografia_origen'], 'tarjeta')
        self.assertNotIn('B000000003', datos)  # leído vacío: nada que poner
        autores = [{'nombre': 'A', 'amazon_autor_id': 'B000000001'}, {'nombre': 'B'},
                   {'nombre': 'C', 'amazon_autor_id': 'B000000002', 'amazon_libros': ['x'], 'amazon_libro_popular': 'x'}]
        self.assertEqual(aa.aplicar_a_autores(autores, datos), 2)
        self.assertEqual(autores[0]['amazon_libro_popular'], 'saga-1')
        self.assertEqual(autores[1], {'nombre': 'B'})
        self.assertEqual(autores[2]['amazon_libros'], ['x'])  # una lectura sin libros no borra
        self.assertEqual(aa.aplicar_a_autores(autores, datos), 0)

    def test_contrato_de_autores(self):
        spec = importlib.util.spec_from_file_location('brc_autores', ROOT / 'scripts/build-reading-catalogue.py')
        brc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brc)
        base = {'slug': 'ana', 'nombre': 'Ana', 'descripcion': 'x' * 60, 'fuentes': [{'titulo': 'Web', 'url': 'https://ana.example/'}], 'fecha_verificacion': '2026-12-20',
                'nacimiento': '1970'}
        autor = dict(base, **aa.datos_catalogo(self.almacen(), {'9788400000014': 'otro'})['B000000001'])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'a.json'
            for caso, valido in ((autor, True), (dict(autor, amazon_biografia_origen='web'), False),
                                 (dict(autor, amazon_libro_popular='otra'), False), (dict(autor, amazon_total_libros=0), False)):
                path.write_text(json.dumps({'schema_version': 1, 'autores': [caso]}), encoding='utf-8')
                if valido:
                    brc.load_author_records(path)
                else:
                    with self.assertRaises(BaseException):
                        brc.load_author_records(path)


if __name__ == '__main__':
    unittest.main()
