"""Offline edition identity, fail-closed parsing, covers and catalogue contracts."""
import collections
import copy
import html
import io
import json
import re
import sys
import tempfile
import unittest
import shutil
from unittest.mock import patch
from urllib.request import Request
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
import recursos_oficiales  # noqa: E402
import reparar_en_origen  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_editorial_sources import SourceError, CachedHTTP, _Redirects, allowed_url, penguin_edition, product_links
from reading_intake_pipeline import make_book, cover_bytes, update_authors, classify, work_key, builder
import reading_intake_pipeline as pipeline
import reading_cover_store as cover_store
from contrato_libros import incumplen

URL = 'https://www.penguinlibros.com/es/fantasia/123-libro-prueba-9780140328721'


def document(**changes):
    product = {'reference': '9780140328721', 'name': 'Obra de prueba', 'category_name': 'Fantasía',
               'description': '<p>Una viajera encuentra una carta olvidada y sigue sus pistas hasta una ciudad abandonada, donde descubre los secretos de una familia separada por la guerra. Edición ilustrada por Ilustradora de prueba.</p>',
               'features': [{'name': k, 'value': v} for k, v in {
                   'Autor': 'Autora de prueba', 'Editorial': 'Salamandra', 'Idioma': 'ES',
                   'Region': 'ES', 'cod_tipo_material': 'ZLIB', 'Fecha de publicación': '2026-10-10',
                   'Tipo de encuadernación': 'Tapa dura', 'Páginas': '240', 'Target de edad': 'Adultos'}.items()],
               'cover': {'large': {'url': 'https://www.penguinlibros.com/es/123-cover/prueba.jpg'}}}
    product.update(changes)
    return '<link rel="canonical" href="' + URL + '"><div data-product="' + html.escape(json.dumps(product), quote=True) + '"></div>'


class DateOrderTests(unittest.TestCase):
    def test_lo_que_sale_ya_va_primero_luego_lo_proximo_y_al_final_lo_publicado(self):
        src = {'id': 'planeta-es', 'provider': 'planeta'}
        other = {'id': 'penguin-es', 'provider': 'penguin'}
        queue = {'https://a/old': src, 'https://a/far': src, 'https://a/refresh': src, 'https://a/tomorrow': src,
                 'https://b/new-9788400000001': other, 'https://a/broken': src, 'https://a/month': src,
                 'https://a/next-week': src}
        dates = {'https://a/old': '2025-03-01', 'https://a/far': '2027-01-15', 'https://a/refresh': '2024-01-01',
                 'https://a/tomorrow': '2026-11-03', 'https://b/new-9788400000001': '2026-10-30',
                 'https://a/month': '2026-11', 'https://a/next-week': '2026-11-09'}
        class FakeHTTP:
            requests = hits = 0; budget = 400
            def get(self, url, **kwargs):
                self.requests += 1
                if url not in dates:
                    raise OSError('sin respuesta')
                return url.encode()
        with patch.object(pipeline, 'read_edition', lambda source, doc, url: {'fecha_publicacion_edicion': dates[url]}):
            documents = pipeline.read_candidates(queue, {'https://a/refresh'}, FakeHTTP(), 60, set(), {}, {'items': {}}, '2026-11-02')
        self.assertIsInstance(documents['https://a/broken'], OSError)
        order = [url for url, _ in pipeline.by_date(queue, {'https://a/refresh'}, documents, '2026-11-02')]
        self.assertEqual(order, ['https://a/refresh', 'https://a/month', 'https://a/tomorrow', 'https://a/next-week',
                                 'https://a/far', 'https://b/new-9788400000001', 'https://a/old', 'https://a/broken'])

    def test_cercania_de_fechas_incompletas_o_ilegibles(self):
        hoy = pipeline.date(2026, 11, 2)
        self.assertEqual(pipeline.cercania('2026-11-04', hoy), (0, 2))
        self.assertEqual(pipeline.cercania('2026-11-05', hoy), (1, 3))
        self.assertEqual(pipeline.cercania('2026', hoy), (0, 0))
        self.assertEqual(pipeline.cercania('2026-10', hoy), (2, 2))
        self.assertEqual(pipeline.cercania('2026-02-30', hoy), (3, 0))
        self.assertEqual(pipeline.cercania('', hoy), (3, 0))

    def test_reading_leaves_budget_for_covers_and_skips_published_or_waiting(self):
        src = {'id': 'penguin-es', 'provider': 'penguin'}
        queue = {f'https://b/l-97884{i:08d}': src for i in range(100)}
        class FakeHTTP:
            requests = hits = 0; budget = 100
            def get(self, url, **kwargs):
                self.requests += 1
                return b''
        http = FakeHTTP()
        state = {'items': {'isbn13:9788400000001': {'retry_after': '2026-11-05'}}}
        with patch.object(pipeline, 'read_edition', lambda source, doc, url: {'fecha_publicacion_edicion': '2026-11-01'}):
            documents = pipeline.read_candidates(queue, set(), http, 10, {'9788400000000'}, {}, state, '2026-11-02')
        self.assertEqual(http.requests, 75)
        self.assertNotIn('https://b/l-9788400000000', documents)
        self.assertNotIn('https://b/l-9788400000001', documents)


def dibujo(size):
    """PNG con trama, como una cubierta de verdad: un lienzo liso se rechaza por vacío."""
    out = io.BytesIO()
    Image.effect_noise(size, 40).convert('RGB').save(out, 'PNG')
    return out.getvalue()


class SourceTests(unittest.TestCase):
    def test_redirects_consume_physical_budget_and_cannot_leave_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = CachedHTTP(Path(tmp), ['www.penguinlibros.com'], budget=2, delay=0)
            handler = _Redirects(http.hosts, http._before_request)
            http._before_request()
            result = handler.redirect_request(Request(URL), None, 302, 'Found', {}, URL + '/')
            self.assertEqual(http.requests, 2)
            self.assertEqual(result.full_url, URL + '/')
            with self.assertRaises(SourceError):
                handler.redirect_request(Request(URL), None, 302, 'Found', {}, URL + '/')
            self.assertEqual(http.requests, 2)
            with self.assertRaises(SourceError):
                handler.redirect_request(Request(URL), None, 302, 'Found', {}, 'https://example.com/other')
            self.assertEqual(http.requests, 2)

    def test_selected_edition_not_recommendations(self):
        value = penguin_edition(document() + document(reference='9780140449136'), URL)
        self.assertEqual(value['isbn13'], '9780140328721')
        self.assertEqual(value['fecha_publicacion_edicion'], '2026-10-10')
        self.assertEqual(value['formato_edicion'], 'tapa-dura')
        self.assertNotIn('precio', value)
        self.assertNotIn('descripcion', value)

    def test_ambiguous_or_wrong_edition_is_pending(self):
        for source in (document() * 2, document(reference='9780140449136'), document().replace('rel="canonical" href="' + URL, 'rel="canonical" href="https://example.com/other')):
            with self.assertRaises(SourceError):
                penguin_edition(source, URL)

    def test_repeated_author_features_preserve_coauthors(self):
        source = document().replace('{&quot;name&quot;: &quot;Autor&quot;,', '{&quot;name&quot;: &quot;Autor&quot;,')
        source = source.replace('], &quot;cover&quot;', ', {&quot;name&quot;: &quot;Autor&quot;, &quot;value&quot;: &quot;Coautor real&quot;}], &quot;cover&quot;')
        self.assertEqual(penguin_edition(source, URL)['autores'], ['Autora de prueba', 'Coautor real'])

    def test_month_remains_month_and_missing_date_rejected(self):
        value = penguin_edition(document().replace('2026-10-10', '2026-10'), URL)
        self.assertEqual((value['fecha_publicacion_edicion'], value['precision_fecha']), ('2026-10', 'mes'))
        with self.assertRaises(SourceError):
            penguin_edition(document().replace('2026-10-10', ''), URL)

    def test_non_spanish_or_missing_cover_rejected(self):
        for source in (document().replace('&quot;ES&quot;', '&quot;FR&quot;'), document(cover={})):
            with self.assertRaises(SourceError):
                penguin_edition(source, URL)

    def test_source_hosts_queries_and_isbn_checksums(self):
        source = ''.join('<a href="' + u + '">x</a>' for u in [URL, URL, URL + '?variant=1', URL.replace('penguinlibros.com', 'example.com'), URL[:-1] + '2'])
        self.assertEqual(product_links(source, URL), [URL])
        for bad in ('http://www.penguinlibros.com/a', 'https://user@www.penguinlibros.com/a', 'https://www.penguinlibros.com.evil.com/a', 'https://www.penguinlibros.com:444/a'):
            with self.assertRaises(SourceError):
                allowed_url(bad, ['www.penguinlibros.com'])

    def test_covers_are_real_optimized_images(self):
        cover, small, dimensions = cover_bytes(dibujo((600, 900)))
        self.assertEqual(dimensions, (600, 900))
        self.assertEqual(Image.open(io.BytesIO(small)).width, 320)
        self.assertEqual(Image.open(io.BytesIO(cover)).format, 'WEBP')
        with self.assertRaises((SourceError, OSError)):
            cover_bytes(b'<html>no cover</html>')

    def test_amazon_square_and_landscape_covers_are_accepted(self):
        for size in ((497, 500), (800, 613), (500, 234),  # cartoné infantil, álbum apaisado, imagen de 500 px
                     (256, 360), (370, 1050)):  # vertical pequeña y libro alargado (26/12)
            self.assertEqual(cover_bytes(dibujo(size), amazon=True)[2], size)
            with self.assertRaises(SourceError):  # en webs editoriales, un cuadrado suele ser un logo
                cover_bytes(dibujo(size))
        for size in ((60, 49), (300, 300), (1000, 300), (160, 240), (1000, 443)):  # marcador, miniaturas, banner, desplegado
            with self.assertRaises(SourceError):
                cover_bytes(dibujo(size), amazon=True)

    def test_un_lienzo_liso_no_es_una_cubierta(self):
        # El hueco 01GPsymQfEL de Amazon (dos azules y una lupa, 464 bytes) sustituyó a una portada el 26/12.
        image = Image.new('RGB', (250, 375), '#2b5c8a')
        ImageDraw.Draw(image).rectangle((0, 0, 250, 60), fill='#1f4468')
        out = io.BytesIO(); image.save(out, 'PNG')
        with self.assertRaisesRegex(SourceError, 'lisa'):
            cover_bytes(out.getvalue(), amazon=True)

    def test_amazon_no_image_placeholder_is_rejected(self):
        # Amazon sirve «Imagen no disponible» como un JPG vertical normal; se publicó así el 06/11.
        placeholder = (Path(__file__).parent / 'fixtures' / 'covers' / 'amazon-imagen-no-disponible.png').read_bytes()
        with self.assertRaisesRegex(SourceError, 'Imagen no disponible'):
            cover_bytes(placeholder, amazon=True)
        # Una portada blanca de verdad, con título y dibujo, sí vale.
        image = Image.new('RGB', (650, 930), 'white')
        draw = ImageDraw.Draw(image)
        draw.rectangle((120, 150, 530, 560), fill='#2a4d7a')
        draw.rectangle((80, 700, 570, 760), fill='#202020')
        out = io.BytesIO(); image.save(out, 'PNG')
        self.assertEqual(cover_bytes(out.getvalue(), amazon=True)[2], (650, 930))


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.record = penguin_edition(document(), URL)
        self.record['cover_use_basis'] = 'Cubierta editorial para identificación bibliográfica.'
        self.book = make_book(self.record, {'name': 'Salamandra', 'slug': 'salamandra'}, 'davidporto-21', '2026-10-20', '/assets/reading-covers/test.png', (600, 900))

    def test_publication_date_is_written_as_a_spanish_long_date(self):
        # la ficha mostraba «Publicación editorial: 2023-07-18» (03/12)
        self.assertNotRegex(self.book['descripcion_breve'], r'\d{4}-\d{2}-\d{2}')
        if len(self.record.get('fecha_publicacion_edicion') or '') == 10:
            self.assertRegex(self.book['descripcion_breve'], r'Publicación editorial: \d{1,2} de [a-z]+ de \d{4}\.')

    def test_nightly_quota_fits_the_run_ceilings(self):
        config = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(config['max_new_books'], 60)
        self.assertLessEqual(config['max_new_books'], pipeline.MAX_NEW_CEILING)
        self.assertLessEqual(config['max_requests'], pipeline.MAX_REQUESTS_CEILING)
        with self.assertRaisesRegex(ValueError, 'techos'):
            pipeline.ingest({**config, 'max_requests': pipeline.MAX_REQUESTS_CEILING + 1}, ROOT, Path(tempfile.mkdtemp()))

    def test_affiliate_search_is_not_fake_product(self):
        self.assertIn('/s?k=9780140328721&tag=davidporto-21', self.book['amazon_busqueda_isbn'])
        self.assertNotIn('url_amazon_afiliada', self.book)
        self.assertNotIn('formatos_compra', self.book)
        self.assertNotIn('aggregateRating', self.book)

    def test_long_seo_titles_remain_bounded_and_distinct(self):
        self.book['titulo'] = 'Un título muy largo ' * 12
        alone = builder.book_title(self.book, {'libros': [self.book]})
        self.assertLessEqual(len(alone), 75)
        self.assertTrue(alone.endswith(' · ' + self.book['autores'][0]), 'sin choque, el título recortado lleva el autor y no el ISBN')
        self.assertNotIn(self.book['isbn13'], alone)
        other = {**self.book, 'id': 'otro-tomo', 'isbn13': '9780140449136'}
        data = {'libros': [self.book, other]}
        title = builder.book_title(self.book, data)
        self.assertLessEqual(len(title), 75)
        self.assertIn(', '.join(self.book['autores']), title)
        self.assertIn(self.book['isbn13'], title)
        self.assertNotEqual(title, builder.book_title(other, data))
        other = {**self.book, 'id': 'otro', 'isbn13': '9780140449136'}
        pair = [self.book, other]
        self.assertNotEqual(builder.book_title(self.book, pair), builder.book_title(other, pair))

    def test_seo_title_stays_bounded_with_a_very_long_signature(self):
        b = {**self.book, 'titulo': 'Historia de las instituciones del reino durante la Edad Moderna y sus fuentes documentales',
             'autores': ['Centro de Estudios Políticos y Constitucionales del Ministerio de la Presidencia']}
        title = builder.book_title(b)
        self.assertLessEqual(len(title), 75, title)
        b['autores'] = ['Universidad Nacional de Educación a Distancia', 'Comisión Interministerial de Ciencia']
        title = builder.book_title(b)
        self.assertLessEqual(len(title), 75, title)
        self.assertIn('Universidad Nacional', title)

    def test_seo_title_drops_edition_note_and_series_before_the_author(self):
        b = {**self.book, 'titulo': 'Lazos de fuego (Academia Bloodwing 2) Edición especial con cantos tintados', 'autores': ['Briar Boleyn']}
        self.assertEqual(builder.book_title(b), 'Lazos de fuego (Academia Bloodwing 2) · Briar Boleyn')
        b['titulo'] = 'Familia, ¿contamos nuestra historia? (¿Me cuentas tu historia?)'
        self.assertEqual(builder.book_title(b), 'Familia, ¿contamos nuestra historia? · Briar Boleyn')

    def test_seo_title_keeps_the_brand_suffix_only_within_sixty_characters(self):
        # Google corta hacia los 60 caracteres: el sufijo no puede empujar fuera al autor.
        b = {**self.book, 'titulo': 'Lazos de fuego', 'autores': ['Briar Boleyn']}
        self.assertEqual(builder.book_title(b), 'Lazos de fuego · Briar Boleyn | Libros recomendados')
        b['titulo'] = 'Lazos de fuego y sangre en la academia'
        title = builder.book_title(b)
        self.assertEqual(title, 'Lazos de fuego y sangre en la academia · Briar Boleyn')
        self.assertLessEqual(len(title + ' | Libros recomendados'), 75)

    def test_long_author_list_keeps_the_first_author(self):
        b = {**self.book, 'titulo': 'Indonesia 2 (Guías de País Lonely Planet) Actualizada con mapas desplegables',
             'autores': ['Virginia Maxwell', 'Ashley Harrell', 'Mark Johanson', 'Paul Harding']}
        title = builder.book_title(b)
        self.assertIn('Virginia Maxwell y otros', title)
        self.assertLessEqual(len(title), 75)

    def test_sibling_titles_with_long_author_keep_the_author(self):
        # Clase: hermanos con el mismo prefijo de título y firma larga no pueden quedar sin autor (ni chocar entre sí).
        autor = 'Vicente J. Valera Gómez de la Peña'
        base = 'Martina mini. Las 1040 preguntas "clave" de la Constitución Española'
        a = {**self.book, 'id': 'a', 'isbn13': '9788430995271', 'autores': [autor], 'titulo': base + ': Constitución Española (Derecho)'}
        b = {**a, 'id': 'b', 'isbn13': '9788430995288', 'titulo': base + ': Ley de procedimiento (Derecho)'}
        titles = [builder.book_title(x, [a, b]) for x in (a, b)]
        self.assertEqual(len(set(titles)), 2, titles)
        for x, t in zip((a, b), titles):
            self.assertTrue(builder.author_in_title(x, t), t)
            self.assertLessEqual(len(t), 75, t)

    def test_two_editions_are_told_apart_by_publisher_not_isbn(self):
        largo = 'Antifrágil: Las cosas que se benefician del desorden y del azar'
        a = {**self.book, 'id': 'a', 'isbn13': '9788408149637', 'autores': ['Nassim Nicholas Taleb'], 'titulo': largo, 'editorial': 'Booket'}
        b = {**a, 'id': 'b', 'isbn13': '9788449330674', 'editorial': 'Ediciones Paidós'}
        self.assertEqual([builder.book_title(x, [a, b]) for x in (a, b)],
                         ['Antifrágil · Nassim Nicholas Taleb · Booket', 'Antifrágil · Nassim Nicholas Taleb · Ediciones Paidós'])
        # Mismo sello: el título no basta para distinguirlas y vuelve el ISBN.
        c = {**a, 'id': 'c', 'isbn13': '9788408149999'}
        self.assertIn('9788408149637', builder.book_title(a, [a, c]))

    def test_special_edition_title_never_collides_with_the_plain_edition(self):
        plain = {**self.book, 'id': 'a', 'titulo': 'La señora Dalloway', 'autores': ['Virginia Woolf']}
        special = {**plain, 'id': 'b', 'titulo': 'La señora Dalloway (edición especial limitada con cantos tintados)'}
        books = [plain, special]
        self.assertNotEqual(builder.book_title(plain, books), builder.book_title(special, books))
        self.assertLessEqual(len(builder.book_title(special, books)), 75)

    def test_catalogue_titles_are_bounded_distinct_and_name_the_author(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        books = [b for b in data['libros'] if b['estado'] == 'publicado']
        # Agrupado por primer firmante una vez, como title_siblings en la build (su caché solo vive dentro de main()):
        # pasar la lista entera por libro era cuadrático y el test se llevaba 381 s de la puerta (05/12).
        # titulos_repetidos es el detector que también usa el reparador de entrada (reparar_en_origen).
        titles = reparar_en_origen.titulos_de(books, builder.book_title)
        incumplen('título único', reparar_en_origen.titulos_repetidos(titles))
        incumplen('título de 75 caracteres como mucho', {i: f'{len(t)} caracteres: {t}' for i, t in titles.items() if len(t) > 75})
        anonymous = {b['id']: f'sin autor en el título: {titles[b["id"]]}' for b in books if not builder.author_in_title(b, titles[b['id']])}
        incumplen('ningún título sin autor (ni abreviado)', anonymous)

    def test_partial_publication_never_gets_fake_day(self):
        self.record.update(precision_fecha='mes', fecha_publicacion_edicion='2026-10')
        b = make_book(self.record, {'name': 'Salamandra', 'slug': 'salamandra'}, 'davidporto-21', '2026-10-20', '/cover.webp', (600, 900))
        self.assertEqual(b['fecha_publicacion_parcial'], '2026-10')
        self.assertNotIn('fecha_publicacion', b)

    def test_los_enlaces_oficiales_de_la_ficha_entran_con_el_libro_y_no_quedan_vacios(self):
        editorial = {'name': 'Salamandra', 'slug': 'salamandra'}
        sin = make_book({**self.record, 'recursos_oficiales': None}, editorial, 'davidporto-21', '2026-10-20', '/cover.webp', (600, 900))
        self.assertNotIn('recursos_oficiales', sin)
        ficha = 'https://www.penguinlibros.com/es/x/1-libro-x-9788400000000'
        con = make_book({**self.record, 'recursos_oficiales': {'ficha_editorial': ficha, 'fragmento': ficha + '/fragmento'}},
                        editorial, 'davidporto-21', '2026-10-20', '/cover.webp', (600, 900))
        self.assertEqual(recursos_oficiales.errores(con['recursos_oficiales']), [])
        self.assertEqual([(r['tipo'], r['fecha_verificacion']) for r in con['recursos_oficiales']],
                         [('ficha_editorial', '2026-10-20'), ('fragmento', '2026-10-20')])

    def test_author_biography_pinned_bibliography_updates(self):
        manual = {'nombre': 'Autora de prueba', 'slug': 'autora', 'nacimiento': '1980-01-01', 'descripcion': 'Manual'}
        payload = {'autores': [copy.deepcopy(manual)]}
        catalogue = {'libros': [self.book]}
        update_authors(payload, catalogue, [self.book], '2026-10-20')
        self.assertEqual(payload['autores'], [manual])
        payload = {'autores': []}
        update_authors(payload, catalogue, [self.book], '2026-10-20')
        profile = copy.deepcopy(payload['autores'][0])
        self.assertEqual(profile['tipo'], 'bibliografico')
        self.assertNotIn('nacimiento', profile)
        update_authors(payload, catalogue, [self.book], '2026-10-20')
        self.assertEqual(payload['autores'], [profile])

    def test_category_and_format_enter_existing_builder(self):
        original = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        data = {'schema_version': 1, 'categorias': original['categorias'], 'libros': [self.book], 'libro_categorias': []}
        cats = classify(self.record, data)
        data['libro_categorias'] = [{'libro_id': self.book['id'], 'categoria_id': c} for c in cats]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cover = root / self.book['portada_local'].lstrip('/')
            cover.parent.mkdir(parents=True)
            Image.new('RGB', (600, 900), 'blue').save(cover)
            publisher = root / 'editoriales/salamandra/index.html'
            publisher.parent.mkdir(parents=True); publisher.touch()
            self.assertEqual(builder.validate(data, root), [self.book])
            self.book['amazon_busqueda_isbn'] = self.book['amazon_busqueda_isbn'].replace('9780140328721', '9780140449136')
            with self.assertRaises(builder.ValidationError):
                builder.validate(data, root)

    def test_planeta_sheet_reveals_isbn_and_is_not_republished(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            source = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
            source['libros'], source['libro_categorias'] = [], []
            (root / 'data/reading-catalogue.json').write_text(json.dumps(source), encoding='utf-8')
            (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': []}), encoding='utf-8')
            shutil.copy(ROOT / 'data/editoriales.json', root / 'data/editoriales.json')
            (root / 'editoriales/seix-barral').mkdir(parents=True); (root / 'editoriales/seix-barral/index.html').touch()
            page_url = 'https://www.planetadelibros.com/libro-cosamala/458658'
            index = 'https://www.planetadelibros.com/libros-novedades/p/1'
            page = (ROOT / 'tests/fixtures/planeta-ficha-cosamala.html').read_text(encoding='utf-8')
            cover_url = re.search(r'href="(https://proassetspdlcom[^"]+)"', page).group(1)
            image = io.BytesIO(); Image.new('RGB', (600, 900), 'blue').save(image, 'PNG')
            responses = {index: ('<a href="/libro-cosamala/458658">libro</a><a href="/libro-roto/1">roto</a>').encode(),
                         page_url: page.encode(), cover_url: image.getvalue()}
            class FakeHTTP:
                def __init__(self, *args, **kwargs):
                    self.requests = self.hits = 0; self.budget = 80
                    FakeHTTP.hosts = args[1]
                def get(self, url, **kwargs):
                    self.requests += 1
                    if url not in responses:
                        raise OSError('sin respuesta')
                    return responses[url]
            config = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
            planeta = next(src for src in config['sources'] if src['provider'] == 'planeta')
            config['sources'] = [planeta]
            config['author_wikipedia']['enabled'] = False
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                today = '2026-10-20'
                first = pipeline.ingest(config, root, root / '.cache', apply=True, today=today)
                second = pipeline.ingest(config, root, root / '.cache', apply=True, today=today)
            self.assertEqual(first['stats']['accepted'], 1, first['state'])
            self.assertIn('proassetspdlcom.cdnstatics2.com', FakeHTTP.hosts)
            saved = catalogue_store.load(root / 'data/reading-catalogue.json')
            book = saved['libros'][0]
            self.assertEqual((book['isbn13'], book['pvp_centimos'], book['editorial']), ('9788432251436', 2090, 'Seix Barral'))
            self.assertEqual(book['fuente_bibliografica_url'], page_url)
            self.assertEqual(book['editorial_slug'], 'seix-barral')
            from reading_catalogue_publishers import catalogue_publisher
            store = {'schema_version': 1, 'editoriales': []}
            self.assertEqual(catalogue_publisher('PAIDÓS CÓMIC', store, page_url, today, directory_names=set(), directory_slugs=set())['grupo'], 'Grupo Planeta')
            self.assertEqual(second['stats']['accepted'], 0)
            self.assertEqual(second['stats']['already_published'], 1)

    def test_bookshop_sheet_without_cover_waits_for_amazon_cover(self):
        from test_reading_ttl_source import ISBN, PAGE, document as ttl_document
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            source = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
            source['libros'], source['libro_categorias'] = [], []
            (root / 'data/reading-catalogue.json').write_text(json.dumps(source), encoding='utf-8')
            (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': []}), encoding='utf-8')
            shutil.copy(ROOT / 'data/editoriales.json', root / 'data/editoriales.json')
            # Las fichas CEGAL llegan en mayúsculas y con el artículo pospuesto.
            sheet = ttl_document().replace('"Obra de prueba"', '"DESTAPE GAY, EL"')
            responses = {'https://www.todostuslibros.com/libros/x_' + ISBN: sheet.encode()}
            class FakeHTTP:
                def __init__(self, *args, **kwargs):
                    self.requests = self.hits = 0; self.budget = 80
                def get(self, url, **kwargs):
                    self.requests += 1
                    if url not in responses:
                        raise OSError('sin respuesta')
                    return responses[url]
            config = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
            config['sources'] = [src for src in config['sources'] if src['provider'] == 'todostuslibros']
            config['author_wikipedia']['enabled'] = False
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                result = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-11-02', isbns=[ISBN, '9788433951670'])
            # Solo entran libros con cubierta (20/12): la ficha de librería no la trae, así que el alta se aplaza
            # sin publicar y el ISBN entra por la vía de Amazon cuando Amazon tenga la imagen.
            self.assertEqual(result['stats']['accepted'], 0, result['state'])
            self.assertEqual(catalogue_store.load(root / 'data/reading-catalogue.json')['libros'], [])
            item = result['state']['items']['isbn13:' + ISBN]
            self.assertEqual(item['retry_after'], '2026-12-02', item)

    def test_bookshop_sitemap_discovers_new_isbns_and_defers_out_of_window_without_rereading(self):
        from test_reading_ttl_source import ISBN, PAGE, document as ttl_document
        index = 'https://www.todostuslibros.com/sitemap.xml'
        sheet = 'https://www.todostuslibros.com/sitemap/7.xml'
        # Dentro de la ventana la ficha tampoco publica: sin cubierta se aplaza 30 días (vía de Amazon).
        for today, retry in (('2026-11-02', '2026-12-02'), ('2028-01-01', '2028-12-31')):
            with self.subTest(today), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'data').mkdir()
                source = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
                source['libros'], source['libro_categorias'] = [], []
                (root / 'data/reading-catalogue.json').write_text(json.dumps(source), encoding='utf-8')
                (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': []}), encoding='utf-8')
                shutil.copy(ROOT / 'data/editoriales.json', root / 'data/editoriales.json')
                responses = {index: f'<?xml version="1.0"?><sitemapindex><sitemap><loc>{sheet}</loc></sitemap></sitemapindex>'.encode(),
                             sheet: f'<?xml version="1.0"?><urlset><url><loc>{PAGE}</loc></url></urlset>'.encode(),
                             PAGE: ttl_document().encode()}
                calls = []
                class FakeHTTP:
                    def __init__(self, *args, **kwargs):
                        self.requests = self.hits = 0; self.budget = 80
                    def get(self, url, **kwargs):
                        self.requests += 1; calls.append(url)
                        return responses[url]
                config = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
                config['sources'] = [src for src in config['sources'] if src['id'] == 'todostuslibros-altas']
                config['author_wikipedia']['enabled'] = False
                with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                    result = pipeline.ingest(config, root, root / '.cache', apply=True, today=today)
                self.assertEqual(calls, [index, sheet, PAGE])
                self.assertEqual(result['stats']['accepted'], 0, result['state'])
                item = result['state']['items']['isbn13:' + ISBN]
                self.assertEqual(item['retry_after'], retry, item)

    def test_work_dedupe_preserves_series_volume(self):
        self.assertEqual(work_key('Obra (edición especial)', ['Autora']), work_key('Obra', ['Autora']))
        self.assertNotEqual(work_key('Obra 2', ['Autora']), work_key('Obra 3', ['Autora']))

    def test_bad_candidate_isolated_manual_book_pinned_and_repeated_run_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            source = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
            # Libro manual sintético (id sin ISBN) a partir de uno real de la carga: no hay manuales en el catálogo.
            real = next(b for b in source['libros'] if b['estado'] == 'publicado' and b.get('portada_local'))
            manual = dict(copy.deepcopy(real), id='lib-0001')
            manual.pop('portadas_formato', None)  # apuntan a otros ficheros del almacén, que aquí no están (#3156)
            source['libro_categorias'] = [dict(r, libro_id='lib-0001') for r in source['libro_categorias'] if r['libro_id'] == real['id']]
            source['libros'] = [manual]
            (root / 'data/reading-catalogue.json').write_text(json.dumps(source), encoding='utf-8')
            (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': []}), encoding='utf-8')
            shutil.copy(ROOT / 'data/editoriales.json', root / 'data/editoriales.json')
            # La portada real vive en el almacén externo; el contrato solo necesita que exista (sin red).
            for key in ('portada_local', 'audio_descripcion'):
                if key not in manual:
                    continue
                target = root / manual[key].lstrip('/')
                target.parent.mkdir(parents=True, exist_ok=True)
                if key == 'portada_local':
                    Image.new('RGB', (manual['portada_ancho'], manual['portada_alto']), 'navy').save(target, 'WEBP')
                else:
                    target.write_bytes((ROOT / manual[key].lstrip('/')).read_bytes())
            for slug in {'salamandra', manual.get('editorial_slug') or 'salamandra'}:
                publisher = root / 'editoriales' / slug / 'index.html'
                publisher.parent.mkdir(parents=True); publisher.touch()
            url2 = URL.replace('9780140328721', '9780140449136')
            bad = URL.replace('9780140328721', '9780141187761')
            index = 'https://www.penguinlibros.com/es/'
            responses = {index: ''.join('<a href="' + u + '">book</a>' for u in [bad, URL, url2]).encode(), bad: document(reference='9780141187761', description='').replace(URL, bad).encode(),
                         URL: document().encode(),
                         url2: document(reference='9780140449136', name='Segunda obra de prueba').replace(URL, url2).replace('prueba.jpg', 'prueba2.jpg').encode()}
            for suffix, color in [('prueba.jpg', 'green'), ('prueba2.jpg', 'red')]:
                image = io.BytesIO(); Image.new('RGB', (600, 900), color).save(image, 'PNG')
                responses['https://www.penguinlibros.com/es/123-cover/' + suffix] = image.getvalue()
            class FakeHTTP:
                def __init__(self, *args, **kwargs):
                    self.requests = self.hits = 0; self.budget = 80
                def get(self, url, **kwargs):
                    self.requests += 1
                    return responses[url]
            config = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
            config['sources'][0]['index_urls'] = [index]
            config['sources'] = config['sources'][:1]  # este contrato es solo de Penguin; Planeta tiene su propia prueba
            config['generate_audio'] = False
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                first = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-10-20')
                saved = (root / 'data/reading-catalogue.json').read_bytes()
                second = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-10-20')
            self.assertEqual((first['stats']['accepted'], first['stats']['pending']), (2, 1))
            self.assertIn('Sinopsis editorial ausente',first['state']['items']['isbn13:9780141187761']['motivo'])
            self.assertEqual(second['stats']['accepted'], 0)
            self.assertEqual((root / 'data/reading-catalogue.json').read_bytes(), saved)
            result = json.loads(saved)
            self.assertEqual(result['libros'][0], manual)
            self.assertEqual(len(result['libros']), 3)
            # Editorial enrichment must survive the weekly metadata refresh.
            result['libro_categorias'].append({'libro_id': result['libros'][1]['id'], 'categoria_id': 'humor'})
            # The nightly Amazon sweep owns these fields: a metadata refresh must keep them.
            result['libros'][1].update(precios_amazon_revision='2026-10-25', formatos_amazon_buscados='2026-10-26')
            (root / 'data/reading-catalogue.json').write_text(json.dumps(result), encoding='utf-8')
            responses[URL] = responses[URL].replace(b'240', b'244')
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                third = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-10-28')
            refreshed = catalogue_store.load(root / 'data/reading-catalogue.json')
            self.assertEqual(third['stats']['updated'], 2)
            self.assertEqual(third['stats']['accepted'], 0)
            self.assertEqual(refreshed['libros'][0], manual)
            self.assertEqual(refreshed['libros'][1]['numero_paginas'], 244)
            self.assertEqual(refreshed['libros'][1]['slug'], result['libros'][1]['slug'])
            self.assertEqual(refreshed['libros'][1]['fecha_publicacion'], '2026-10-10')
            self.assertEqual(refreshed['libros'][1]['precios_amazon_revision'], '2026-10-25')
            self.assertEqual(refreshed['libros'][1]['formatos_amazon_buscados'], '2026-10-26')
            self.assertIn({'libro_id': result['libros'][1]['id'], 'categoria_id': 'humor'}, refreshed['libro_categorias'])
            # A partial source response must never replace a real synopsis with
            # the generated bibliographic fallback on the next weekly refresh.
            complete = responses[URL]
            responses[URL] = document(description='').encode()
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                missing = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-11-05')
            preserved = catalogue_store.load(root / 'data/reading-catalogue.json')
            self.assertEqual(preserved['libros'][1],refreshed['libros'][1])
            self.assertIn('Sinopsis editorial ausente',missing['state']['items']['isbn13:9780140328721']['ultima_revision_error'])
            responses[URL] = complete
            # A changed source identity is quarantined while its public entry survives.
            responses[URL] = responses[URL].replace(b'Autora de prueba', b'Otra autora')
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                fourth = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-11-13')
            evidence = fourth['state']['items']['isbn13:9780140328721']
            self.assertEqual(evidence['estado_ingesta'], 'publicado')
            self.assertIn('ultima_revision_error', evidence)
            final = catalogue_store.load(root / 'data/reading-catalogue.json')
            self.assertEqual(final['libros'][1], refreshed['libros'][1])


    def test_thin_candidate_waits_instead_of_breaking_the_batch(self):
        """Sinopsis corta y sin páginas: solo admite «para quién»; queda pendiente y no tumba la puerta de tests."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data').mkdir()
            source = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
            source['libros'], source['libro_categorias'] = [], []
            (root / 'data/reading-catalogue.json').write_text(json.dumps(source), encoding='utf-8')
            (root / 'data/reading-authors.json').write_text(json.dumps({'schema_version': 1, 'autores': []}), encoding='utf-8')
            shutil.copy(ROOT / 'data/editoriales.json', root / 'data/editoriales.json')
            (root / 'editoriales/salamandra').mkdir(parents=True); (root / 'editoriales/salamandra/index.html').touch()
            index = 'https://www.penguinlibros.com/es/'
            thin = document(description='<p>Una viajera sigue una carta olvidada hasta una ciudad sin nombre.</p>', features=[f for f in json.loads(html.unescape(re.search(r'data-product="([^"]+)"', document()).group(1)))['features']
                                      if f['name'] != 'Páginas'])
            image = io.BytesIO(); Image.new('RGB', (600, 900), 'green').save(image, 'PNG')
            responses = {index: ('<a href="' + URL + '">book</a>').encode(), URL: thin.encode(),
                         'https://www.penguinlibros.com/es/123-cover/prueba.jpg': image.getvalue()}
            class FakeHTTP:
                def __init__(self, *args, **kwargs):
                    self.requests = self.hits = 0; self.budget = 80
                def get(self, url, **kwargs):
                    self.requests += 1
                    return responses[url]
            config = json.loads((ROOT / 'data/reading-intake-config.json').read_text(encoding='utf-8'))
            config['sources'][0]['index_urls'] = [index]
            config['sources'] = config['sources'][:1]
            config['generate_audio'] = False
            config['author_wikipedia']['enabled'] = False
            with patch.object(pipeline, 'CachedHTTP', FakeHTTP):
                result = pipeline.ingest(config, root, root / '.cache', apply=True, today='2026-10-20')
            self.assertEqual((result['stats']['accepted'], result['stats']['pending']), (0, 1))
            item = result['state']['items']['isbn13:9780140328721']
            self.assertEqual(item['estado_ingesta'], 'pendiente_datos')
            self.assertIn('Datos insuficientes para orientar', item['motivo'])
            self.assertEqual(catalogue_store.load(root / 'data/reading-catalogue.json')['libros'], [])


class PendingRetryTests(unittest.TestCase):
    def test_due_pending_books_are_retried_even_if_indexes_no_longer_list_them(self):
        # Regresión: 3 fichas de Penguin con el UTF-8 roto del 20/10 seguían pendientes semanas después del arreglo.
        item = lambda url, retry, motivo='utf-8 codec cannot decode': {
            'estado_ingesta': 'pendiente_datos', 'fuente': url, 'retry_after': retry, 'motivo': motivo}
        state = {'items': {
            'a': item('https://www.penguinlibros.com/es/a-1', '2026-10-23'),
            'b': item('https://www.penguinlibros.com/es/b-2', '2026-11-09'),
            'c': {**item('https://www.penguinlibros.com/es/c-3', '2026-10-01', 'Edición fuera de la ventana de selección'),
                  'lectura': pipeline.READER_REVISION},
            'd': item('https://www.penguinlibros.com/es/d-4', '2026-10-20'),
            'e': {'estado_ingesta': 'publicado', 'fuente': 'https://www.penguinlibros.com/es/e-5', 'retry_after': ''},
        }}
        due = pipeline.retry_pending(state, {'https://www.penguinlibros.com/es/d-4': {}}, '2026-11-04')
        self.assertEqual(due, ['https://www.penguinlibros.com/es/a-1'])  # d ya está en cola, b no ha vencido, c es definitivo

    def test_lasting_rejections_from_an_older_reader_are_read_again(self):
        # 08/11: 606 rechazos «no castellano» por un fallo del lector, con retry_after a 180 días.
        old = {'estado_ingesta': 'pendiente_datos', 'retry_after': '2027-05-01', 'primera_deteccion': '2026-11-01',
               'motivo': 'Edición no identificada como castellano', 'fuente': 'https://www.todostuslibros.com/libros/x_978'}
        current = {**old, 'fuente': old['fuente'] + '1', 'lectura': pipeline.READER_REVISION}
        state = {'items': {'old': old, 'current': current}}
        self.assertFalse(pipeline.waiting(old, '2026-11-08'))
        self.assertTrue(pipeline.waiting(current, '2026-11-08'))
        self.assertEqual(pipeline.retry_pending(state, {}, '2026-11-08'), [old['fuente']])
        many = {'items': {str(i): {**old, 'fuente': f'https://x.test/{i}'} for i in range(pipeline.STALE_RETRY + 5)}}
        self.assertEqual(len(pipeline.retry_pending(many, {}, '2026-11-08')), pipeline.STALE_RETRY)

    def test_retries_are_capped_per_run(self):
        state = {'items': {str(i): {'estado_ingesta': 'pendiente_datos', 'fuente': f'https://x.test/{i}',
                                    'retry_after': f'2026-10-{10 + i}', 'motivo': 'timeout'} for i in range(9)}}
        due = pipeline.retry_pending(state, {}, '2026-11-04')
        self.assertEqual(due, [f'https://x.test/{i}' for i in range(pipeline.RETRY_PENDING)])


    def test_cached_retry_outlives_stale_git_pending(self):
        old = {'estado_ingesta': 'pendiente_datos', 'retry_after': '2026-10-23', 'intentos': 1}
        retried = {'estado_ingesta': 'pendiente_datos', 'retry_after': '2026-11-08', 'intentos': 2}
        self.assertTrue(pipeline.newer_pending(None, retried))
        self.assertTrue(pipeline.newer_pending(old, retried))
        self.assertTrue(pipeline.newer_pending({'estado_ingesta': 'pendiente_datos'}, retried))  # sin fecha: el más antiguo
        self.assertFalse(pipeline.newer_pending(retried, old))
        self.assertFalse(pipeline.newer_pending({'estado_ingesta': 'publicado'}, retried))  # lo publicado manda en Git

if __name__ == '__main__':
    unittest.main()
