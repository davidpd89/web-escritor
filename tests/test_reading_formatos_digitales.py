"""Kindle y audiolibro que Amazon vende no se pierden (11/12/2026, tarea ia-formatos).

Una muestra real de 60 fichas contra Amazon dio 9 libros sin el Kindle que sí existe y 2 sin su audiolibro. Tres causas de
clase, no de libro:
  1. la búsqueda usaba el título entero con subtítulo y serie («… : 3 (28 días)») y Amazon respondía vacío;
  2. el Kindle encontrado se descartaba si el título no era idéntico (serie entre paréntesis, subtítulo distinto);
  3. Audible nunca se buscaba (el índice del Kindle no lo trae) y su encuadernación («Audible Audiolibro») no se traducía.
Ids de la muestra: isbn-9788417860790 (El infinito en un junco, Kindle y audio), isbn-9791399335279 (Él te ha sido infiel),
isbn-9788409951048 (El tao para ti), isbn-9788409937707, isbn-9791399105988, isbn-9788409905829 (Sigue adelante).
Sin llamadas a Amazon.
"""
import copy
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_amazon_market as m  # noqa: E402

NOW = datetime(2026, 12, 12, 3, tzinfo=timezone.utc)
TAG = 'contrato-21'


def setUpModule():
    # Estas pruebas son del cambio de método del 12/12 (consulta corta + audio); el del 15/12 (getVariations) tiene las suyas
    # en test_amazon_variaciones_formatos.py.
    global _method
    _method = patch.object(m, 'DISCOVERY_METHOD_DAY', date(2026, 12, 12))
    _method.start()


def tearDownModule():
    _method.stop()


def book(**extra):
    return {'id': 'isbn-9788417860790', 'estado': 'publicado', 'isbn13': '9788417860790',
            'titulo': 'El infinito en un junco: La invención de los libros en el mundo antiguo',
            'autores': ['Irene Vallejo'], 'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2019-09-26',
            'formatos_compra': [{'formato': 'tapa-blanda', 'url': f'https://www.amazon.es/dp/8417860797?tag={TAG}',
                                 'precio_centimos': 2090}], **extra}


def digital(asin, title, binding, author='Vallejo, Irene', languages=('Español',), amount=13.29):
    info = {'title': {'displayValue': title},
            'byLineInfo': {'contributors': [{'name': author, 'role': 'Autor'}]},
            'classifications': {'binding': {'displayValue': binding}}}
    if languages is not None:
        info['contentInfo'] = {'languages': {'displayValues': [{'displayValue': l} for l in languages]}}
    return {'asin': asin, 'itemInfo': info,
            'offersV2': {'listings': [{'condition': {'value': 'New'}, 'availability': {'type': 'IN_STOCK'},
                                       'price': {'money': {'amount': amount, 'currency': 'EUR'}}}]}}


def results(*items):
    return {'searchResult': {'items': list(items)}}


def offers(payload, **extra):
    return {o['formato']: o for o in m.select_offers(book(**extra), payload, TAG, NOW)}


class DigitalMatchTests(unittest.TestCase):
    def test_kindle_with_the_series_in_brackets_is_the_same_book(self):
        got = offers(results(digital('B07VKLH7QG', 'El infinito en un junco: La invención de los libros en el mundo antiguo (Biblioteca de Ensayo / Serie mayor nº 105)', 'Versión Kindle')))
        self.assertEqual({f: o['precio_centimos'] for f, o in got.items()}, {'ebook': 1329})

    def test_kindle_with_another_subtitle_or_punctuation_is_accepted(self):
        for ours, theirs in [('Mientras tanto... aquí estoy contigo: Poemas para recordar quién eres', 'Mientras tanto... aquí estoy contigo.: Poemas para recordar quién eres y descubrir todo lo que puedes llegar a ser'),
                             ('Él te ha sido infiel: No te lo estás imaginando: 3 (28 días)', 'Él te ha sido infiel: No te lo estás imaginando (28 Días para volver a respirar...)')]:
            got = offers(results(digital('B0HS99VV4V', theirs, 'Versión Kindle', author='Luna, Runa')), titulo=ours, autores=['Runa Luna'])
            self.assertEqual(list(got), ['ebook'], ours)

    def test_audible_has_no_language_and_its_binding_is_translated(self):
        got = offers(results(digital('B08B8Z4FGK', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Audible Audiolibro', languages=[], amount=13.82)))
        self.assertEqual({f: o['precio_centimos'] for f, o in got.items()}, {'audiolibro': 1382})

    def test_still_rejected(self):
        title = 'El infinito en un junco: La invención de los libros en el mundo antiguo'
        self.assertEqual(offers(results(digital('B000000001', title, 'Versión Kindle', author='Otra, Persona'))), {}, 'otro autor')
        self.assertEqual(offers(results(digital('B000000002', title, 'Versión Kindle', languages=['Inglés']))), {}, 'Kindle en otro idioma')
        self.assertEqual(offers(results(digital('B000000003', 'El viejo y el mar', 'Versión Kindle'))), {}, 'otro libro del mismo autor')
        self.assertEqual(offers(results(digital('B000000004', 'Diario de Greg 21: Montando un pollo', 'Versión Kindle', author='Kinney, Jeff')),
                                titulo='Diario de Greg 20: Hermano mayor', autores=['Jeff Kinney']), {}, 'otro tomo')
        self.assertEqual(offers(results(digital('B000000005', title, 'Versión Kindle')),
                                titulo='El infinito en un junco (edición limitada · cantos tintados)'), {}, 'otra edición')


    def test_a_kindle_at_99_cents_is_a_real_price_but_paper_below_one_euro_is_not(self):
        """«El tao para ti» (isbn-9788409951048) cuesta 0,99 € en Kindle: el suelo de 1 € lo descartaba."""
        cheap = digital('B0HS3GJ2PV', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Versión Kindle', amount=0.99)
        self.assertEqual(offers(results(cheap))['ebook']['precio_centimos'], 99)
        paper = digital('8417860797', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Tapa blanda', amount=0.99)
        paper['itemInfo']['externalIds'] = {'eans': {'displayValues': ['9788417860790']}}
        self.assertEqual(offers(results(paper), formatos_compra=[]), {})

    def test_a_kindle_at_89_cents_is_a_real_price(self):
        """«El oráculo de Yuggoth» cuesta 0,89 € en Kindle (el mínimo de 0,99 $ en euros)."""
        cheap = digital('B0HS3GJ2PV', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Versión Kindle', amount=0.89)
        self.assertEqual(offers(results(cheap))['ebook']['precio_centimos'], 89)

    def test_another_work_with_the_same_title_is_not_the_book(self):
        graphic = digital('B0D3G7DQMJ', 'El infinito en un junco (adaptación gráfica): Nueva versión revisada y aumentada', 'Versión Kindle', amount=10.44)
        self.assertEqual(offers(results(graphic)), {})

    def test_sibling_volumes_with_the_same_first_words_are_not_the_book(self):
        sibling = digital('B000000009', 'Dune: Los hijos de Dune', 'Versión Kindle', author='Herbert, Frank')
        self.assertEqual(offers(results(sibling), titulo='Dune: Mesías', autores=['Frank Herbert']), {})
        same = digital('B000000010', 'Dune', 'Versión Kindle', author='Herbert, Frank')
        self.assertEqual(list(offers(results(same), titulo='Dune: Mesías', autores=['Frank Herbert'])), ['ebook'],
                         'Amazon omite el subtítulo: sin nada que comparar')

    def test_series_order_titles_reach_the_digital_flag(self):
        got = offers(results(digital('B000000011', 'Montando un pollo: Diario de Greg 21', 'Versión Kindle', author='Kinney, Jeff')),
                     titulo='Diario de Greg 21 - Montando un pollo', autores=['Jeff Kinney'])
        self.assertEqual(list(got), ['ebook'])

    def test_audio_without_language_needs_a_distinctive_title(self):
        short = digital('B000000012', 'Coraline', 'Audible Audiolibro', author='Gaiman, Neil', languages=[])
        self.assertEqual(offers(results(short), titulo='Coraline', autores=['Neil Gaiman']), {})
        long_ = digital('B000000013', 'El infinito en un junco', 'Audible Audiolibro', languages=[])
        self.assertEqual(list(offers(results(long_))), ['audiolibro'])

    def test_a_verified_sibling_asin_tolerates_amazons_way_of_writing_the_author(self):
        """Kindle/audio hermanos ya verificados por la ficha del libro (en formatos_compra) sin precio por «González, Dra.Olga»:
        309 entradas sin precio en el catálogo, 74 se arreglan con esta regla (isbn-9791388306181, isbn-9791388042775, isbn-9791387906115…)."""
        def priced(name, title='Tribanas'):
            kindle = digital('B0HKNOWN01', title, 'Versión Kindle', author=name)
            return offers(results(kindle), titulo='Tribanas (Spanish Edition)', autores=['Olga González Domínguez'],
                          formatos_compra=[{'formato': 'ebook', 'url': 'https://www.amazon.es/dp/B0HKNOWN01'}])
        self.assertEqual(list(priced('González, Dra.Olga')), ['ebook'])
        self.assertEqual(priced('Pérez, Juan'), {}, 'otra persona')
        self.assertEqual(priced('González, Dra.Olga', title='Otro libro distinto'), {}, 'otro título')

    def test_books_of_one_author_sharing_the_words_before_the_colon_are_not_each_other(self):
        """«Objetivo: Cheesecake perfecto» y «Objetivo: Galleta perfecta» (Alma Obregón): mismo prefijo, obras distintas."""
        cookie = digital('B000000020', 'Objetivo: Galleta perfecta', 'Versión Kindle', author='Obregón, Alma')
        self.assertEqual(offers(results(cookie), titulo='Objetivo: Cheesecake perfecto (Cocina casera)', autores=['Alma Obregón']), {})

    def test_the_identical_title_wins_over_a_cheaper_similar_one(self):
        exact = digital('B07VKLH7QG', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Versión Kindle', amount=13.29)
        similar = digital('B0D3G7DQMJ', 'El infinito en un junco: La invención de los libros (Ensayo)', 'Versión Kindle', amount=9.99)
        got = offers(results(similar, exact))
        self.assertEqual(got['ebook']['precio_centimos'], 1329)


class SearchTests(unittest.TestCase):
    def test_titulo_para_google_sin_numero_de_coleccion_ni_doble_idioma(self):
        # 26/12: así salían 447 autores en Google.
        import importlib.util
        spec = importlib.util.spec_from_file_location('builder_snippet', Path(__file__).resolve().parents[1] / 'scripts/build-reading-catalogue.py')
        b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(b)
        for dato, esperado in (('El tigre y el lobo: 119', 'El tigre y el lobo'), ('Twisted Love: 1', 'Twisted Love'),
                               ('Mala fama / Bad Reputation: 1', 'Mala fama'), ('El niño que fuimos / The Child We Were', 'El niño que fuimos'),
                               ('Nana nº 01/07: 1', 'Nana nº 01/07'), ('1984', '1984'), ('Fahrenheit 451', 'Fahrenheit 451'),
                               ('Las 4:50 de Paddington', 'Las 4:50 de Paddington'), ('2666', '2666')):
            self.assertEqual(b._short_title(dato), esperado, dato)

    def test_short_title(self):
        for title, short in [('Él te ha sido infiel: No te lo estás imaginando: 3 (28 días)', 'Él te ha sido infiel'),
                             ('Todos los demonios del Cielo: La caída del cielo: Libro 2 (Romantasy)', 'Todos los demonios del Cielo'),
                             ('Mientras tanto... aquí estoy contigo: Poemas', 'Mientras tanto... aquí estoy contigo'),
                             ('Coraline', 'Coraline'), ('(Sin título)', '(Sin título)')]:
            self.assertEqual(m.search_title({'titulo': title}), short)

    def test_queries(self):
        sent = []
        provider = m.CreatorsPrices('id', 'secret', TAG)
        provider.headers = lambda: {}
        provider.post = lambda url, payload, headers=None, retries=3: sent.append(payload) or {}
        b = book(titulo='Él te ha sido infiel: No te lo estás imaginando: 3 (28 días)', autores=['Álvaro Montes Navarro'])
        provider.discover(b)
        provider.discover_audio(b)
        self.assertEqual([(q['searchIndex'], q['keywords']) for q in sent],
                         [('KindleStore', 'Él te ha sido infiel Álvaro Montes Navarro'),
                          ('Books', 'Él te ha sido infiel Álvaro Montes Navarro audible')])


class Provider:
    def __init__(self, kindle=None, audio=None):
        self.calls, self.kindle, self.audio = [], kindle, audio

    def __call__(self, b):
        self.calls.append('isbn')
        return {}

    def discover(self, b):
        self.calls.append(('kindle', b['id']))
        return self.kindle or {}

    def discover_audio(self, b):
        self.calls.append(('audio', b['id']))
        return self.audio or {}

    def items(self, asins):
        self.calls.append(('items', list(asins)))
        return {}


class DiscoveryTests(unittest.TestCase):
    def test_a_book_priced_by_its_intake_today_is_searched_tonight(self):
        """«Sigue adelante» entró con precio del día y sin búsqueda de formatos: su Kindle esperó a la noche siguiente."""
        new = dict(book(id='isbn-9788409905829', isbn13='9788409905829', fecha_publicacion='2026-12-10'),
                   precios_amazon_revision='2026-12-12')
        new['formatos_compra'] = []
        provider = Provider(kindle=results(digital('B0HTK9PJ4X', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Versión Kindle', amount=7.99)))
        catalogue = {'libros': [new]}
        m.refresh_offers(catalogue, {'offers': []}, provider, TAG, NOW, sweep_days=1)
        self.assertIn(('kindle', new['id']), provider.calls)
        self.assertIn(('audio', new['id']), provider.calls, 'con Kindle encontrado se busca el audiolibro')
        self.assertEqual([o['formato'] for o in new['formatos_compra']], ['ebook'])
        self.assertEqual(new['formatos_amazon_buscados'], '2026-12-12')

    def test_a_404_on_the_audio_search_is_a_miss_not_an_outage(self):
        """Un libro sin audiolibro (404 de Creators) no puede parar el barrido ni descartar el Kindle ya encontrado."""
        class NoAudio(Provider):
            def discover_audio(self, b):
                self.calls.append(('audio', b['id']))
                raise m.NotFound('Amazon Creators HTTP 404')
        kindle = results(digital('B0HTK9PJ4X', 'El infinito en un junco: La invención de los libros en el mundo antiguo', 'Versión Kindle', amount=7.99))
        books = [dict(book(id=f'isbn-{i}', formatos_compra=[]), precios_amazon_revision='2026-12-11') for i in range(2)]
        _, stats = m.refresh_offers({'libros': books}, {'offers': []}, NoAudio(kindle=kindle), TAG, NOW, sweep_days=1)
        self.assertNotIn('status', stats)
        self.assertEqual([[o['formato'] for o in b['formatos_compra']] for b in books], [['ebook'], ['ebook']])
        self.assertEqual(stats['errores_amazon'], {'NotFound': 2})

    def test_audio_is_only_searched_when_the_book_has_a_kindle(self):
        plain = dict(book(), formatos_compra=[], precios_amazon_revision='2026-12-11')
        provider = Provider()
        m.refresh_offers({'libros': [plain]}, {'offers': []}, provider, TAG, NOW, sweep_days=1)
        self.assertEqual([c for c in provider.calls if isinstance(c, tuple) and c[0] == 'audio'], [])

    def test_books_searched_before_the_method_change_are_searched_again_once(self):
        old = book(formatos_amazon_buscados='2026-12-08')
        self.assertEqual(m.discovery_reason(old, NOW), 'metodo')
        old['formatos_amazon_buscados'] = '2026-12-12'
        self.assertIsNone(m.discovery_reason(old, NOW))

    def test_the_backfill_lists_every_old_search_newest_first_and_never_by_count(self):
        """El relleno no tiene tope de libros (solo el tiempo de la carga y el 429 de Amazon): salen todos, los recientes antes."""
        books = [dict(book(id=f'lib-{i}', fecha_publicacion=(date(2026, 1, 1) + timedelta(days=i)).isoformat()),
                      formatos_amazon_buscados='2026-12-08') for i in range(30)]
        queue = m.discovery_queue(books, NOW, '2026-12-12')
        self.assertEqual([b['id'] for b in queue], [f'lib-{i}' for i in range(29, -1, -1)])
        for b in queue[:4]:
            b['formatos_amazon_buscados'] = '2026-12-12'  # otra carga del mismo día ya los buscó
        self.assertEqual(len(m.discovery_queue(books, NOW, '2026-12-12')), 26)

    def test_new_books_and_release_days_come_before_the_backfill(self):
        books = [dict(book(id=f'old-{i}'), formatos_amazon_buscados='2026-12-08') for i in range(5)]
        books += [dict(book(id=f'new-{i}'), formatos_amazon_buscados=None) for i in range(3)]
        queue = m.discovery_queue(books, NOW, '2026-12-12')
        self.assertEqual({b['id'] for b in queue[:3]}, {'new-0', 'new-1', 'new-2'})
        self.assertEqual(len(queue), 8)


if __name__ == '__main__':
    unittest.main()
