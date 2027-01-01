"""Ficha de autor: ediciones de una misma obra agrupadas y autores parecidos solo por géneros (auditoría 23/11)."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("builder_author_page", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def cat(cid, tipo='genero'):
    return {'id': cid, 'nombre': cid.title(), 'tipo': tipo, 'activa': True, 'orden': 0}


class EditionGroupingTest(unittest.TestCase):
    def test_special_editions_join_the_same_work(self):
        books = [{'id': '2', 'titulo': 'Dioses del juego 3. The Keeper (Edición especial)'},
                 {'id': '1', 'titulo': 'Dioses del juego 3. The Keeper'},
                 {'id': '3', 'titulo': 'It: Edición limitada a precio especial'},
                 {'id': '4', 'titulo': 'It'},
                 {'id': '5', 'titulo': 'Carrie'}]
        groups = builder.group_editions(books)
        self.assertEqual([(m['id'], [o['id'] for o in rest]) for m, rest in groups], [('2', ['1']), ('3', ['4']), ('5', [])])

    def test_an_adaptation_is_not_listed_as_another_edition_of_the_original(self):
        # Ronda 86 (16/12): «Odisea (cómic)» (64 págs.) salía en «Otras ediciones» de «Odisea» (448 págs.); lo mismo con
        # Don Quijote y La isla del tesoro. Un cómic con un cómic sí se agrupa; «(Mi primer cómic)» es una colección.
        books = [{'id': '1', 'titulo': 'Odisea. Edición limitada con cantos decorados'}, {'id': '2', 'titulo': 'Odisea (cómic) (Austral Cómic)'},
                 {'id': '3', 'titulo': 'Odisea'}, {'id': '4', 'titulo': 'Odisea (Cómic)'},
                 {'id': '5', 'titulo': 'Pandilla Paloma 3'}, {'id': '6', 'titulo': 'Pandilla Paloma 3 (Mi primer cómic)'},
                 {'id': '7', 'titulo': 'Croqueta 3'}, {'id': '8', 'titulo': 'Croqueta 3 (Novela grafica)'}]
        groups = builder.group_editions(books)
        self.assertEqual([(m['id'], [o['id'] for o in rest]) for m, rest in groups],
                         [('1', ['3']), ('2', ['4']), ('5', ['6']), ('7', []), ('8', [])])

    def test_different_works_stay_apart(self):
        self.assertNotEqual(builder.edition_key('El resplandor'), builder.edition_key('Doctor Sueño'))

    def test_a_parenthesis_without_edition_words_distinguishes_works(self):
        # Revisión Codex de la PR #1546: dos manuales distintos de Javier Rodrigo Agulló se fundían en uno.
        base = 'MP 1782. Nivel básico de Prevención de riesgos laborales'
        books = [{'id': '1', 'titulo': base + ' (Química)'}, {'id': '2', 'titulo': 'La ratonera (Biblioteca Agatha Christie)'},
                 {'id': '3', 'titulo': base + ' (Hostelería y Turismo)'}, {'id': '4', 'titulo': 'La ratonera'},
                 {'id': '5', 'titulo': base}, {'id': '6', 'titulo': 'It (Bolsillo)'}, {'id': '7', 'titulo': 'It'}]
        groups = builder.group_editions(books)
        # Dos materias distintas: dos obras (la sin paréntesis va con la primera). Una colección sola no separa.
        self.assertEqual([(m['id'], [o['id'] for o in rest]) for m, rest in groups], [('1', ['5']), ('2', ['4']), ('3', []), ('6', ['7'])])


class SimilarAuthorsTest(unittest.TestCase):
    def setUp(self):
        cats = [cat('terror'), cat('narrativa'), cat('romance'), cat('adultos', 'edad')]
        links = {'a': ['terror', 'narrativa', 'adultos'], 'b': ['terror', 'adultos'], 'c': ['narrativa', 'adultos'],
                 'd': ['romance', 'narrativa'], 'e': ['narrativa'], 'f': ['terror']}
        self.data = {'categorias': cats, 'libro_categorias': [{'libro_id': b, 'categoria_id': c} for b, cs in links.items() for c in cs]}
        self.books = [{'id': 'a', 'autores': ['King']}, {'id': 'b', 'autores': ['Straub']}, {'id': 'c', 'autores': ['Común']},
                      {'id': 'd', 'autores': ['Romántica']}, {'id': 'e', 'autores': ['Otra']}, {'id': 'f', 'autores': ['Varios autores']}]
        self.authors = [{'nombre': n} for n in ('King', 'Straub', 'Común', 'Romántica', 'Otra', 'Varios autores')]

    def test_rare_genre_weighs_more_and_collectives_are_left_out(self):
        names = [o['nombre'] for o in builder.similar_authors({'nombre': 'King'}, self.data, self.books, self.authors)]
        self.assertEqual(names[0], 'Straub')  # comparte «terror», menos frecuente que «narrativa»
        self.assertNotIn('Varios autores', names)
        self.assertNotIn('King', names)

    def test_age_alone_never_relates(self):
        names = [o['nombre'] for o in builder.similar_authors({'nombre': 'Romántica'}, self.data, self.books, self.authors)]
        self.assertNotIn('Straub', names)  # solo comparten la edad, que no cuenta

    def test_the_model_is_built_once_per_catalogue(self):
        # 04/12: dos llamadas por autor recorrían el catálogo entero (234 s del build con 17.290 libros).
        calls = []
        original = builder.categories
        builder.categories = lambda *a, **k: calls.append(1) or original(*a, **k)
        try:
            for a in self.authors:
                builder.similar_authors(a, self.data, self.books, self.authors)
                builder.similar_authors(a, self.data, self.books, self.authors, limit=8)
        finally:
            builder.categories = original
        self.assertEqual(len(calls), len(self.books))

    def test_a_new_book_list_rebuilds_the_model(self):
        self.assertIn('Straub', [o['nombre'] for o in builder.similar_authors({'nombre': 'King'}, self.data, self.books, self.authors)])
        fewer = [b for b in self.books if b['id'] != 'b']
        self.assertNotIn('Straub', [o['nombre'] for o in builder.similar_authors({'nombre': 'King'}, self.data, fewer, self.authors)])


class ParecidosPorLectoresTest(unittest.TestCase):
    """01/01/2027: el 80 % de los autores de «Si te gusta X» empezaba por «A»: a igual género se cogían por orden alfabético."""
    def setUp(self):
        self.nombres = [f'{letra}{n} Autor' for letra in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' for n in range(10)]
        self.books = [{'id': n, 'autores': [n]} for n in self.nombres]
        self.data = {'categorias': [cat('terror'), cat('romance')],
                     'libro_categorias': [{'libro_id': n, 'categoria_id': 'terror'} for n in self.nombres[:-1]]
                     + [{'libro_id': self.nombres[-1], 'categoria_id': 'romance'}]}
        self.authors = [{'nombre': n} for n in self.nombres]

    def parecidos(self, nombre, votos=None, **k):
        with mock.patch.object(builder, 'audit_ratings', lambda *a: votos or {}):
            return [o['nombre'] for o in builder.similar_authors({'nombre': nombre}, self.data, self.books, self.authors, **k)]

    def test_a_igual_genero_van_los_mas_leidos_y_no_los_primeros_del_abecedario(self):
        votos = {n: (4.0, 1000) for n in self.nombres[:-1] if n[0] in 'MNPQRSTU'}
        citados = [n for a in self.nombres[:30] for n in self.parecidos(a, votos)]
        self.assertEqual({n[0] for n in citados} & set('ABC'), set())
        self.assertGreater(len(set(citados)), 25)  # repartidos: no los mismos seis en todas las fichas
        self.assertEqual(self.parecidos('A1 Autor', votos), self.parecidos('A1 Autor', votos))

    def test_primero_los_que_comparten_lectores_aunque_sean_de_otro_genero(self):
        otro = self.nombres[-1]
        self.books[3]['tambien_vieron'] = [otro, 'no-esta']
        self.assertEqual(self.parecidos(self.nombres[3])[0], otro)
        self.assertEqual(self.parecidos(otro), [self.nombres[3]])  # y en el otro sentido

    def test_dos_libros_con_un_autor_en_comun_no_cuentan(self):
        self.books.append({'id': 'x', 'autores': ['A0 Autor', self.nombres[-1]], 'tambien_vieron': ['A0 Autor']})
        self.assertNotIn(self.nombres[-1], builder.autores_vecinos(self.books))

    def test_la_ficha_conserva_los_de_su_texto_y_no_repite(self):
        propio, otro, lector = self.nombres[0], self.nombres[50], self.nombres[-1]
        self.books[0]['tambien_vieron'] = [lector]
        own = {'parecidos': [{'nombre': otro, 'motivo': 'Comparten el miedo.'}, {'nombre': 'Sin ficha', 'motivo': 'x'}]}
        con_ficha = {a['nombre']: a for a in self.authors}
        related = builder.similar_authors({'nombre': propio}, self.data, self.books, self.authors)
        with mock.patch.object(builder, 'libro_de_autor', lambda *a: None):
            filas = builder.parecidos_de_la_ficha({'nombre': propio}, own, related, con_ficha, self.data, self.books, self.data['categorias'])
        nombres = [o['nombre'] for o, _ in filas]
        self.assertEqual(nombres[:2], [lector, otro])
        self.assertEqual(len(nombres), len(set(nombres)))
        self.assertEqual((len(nombres), dict((o['nombre'], m) for o, m in filas)[otro]), (6, 'Comparten el miedo.'))


class PublicationBoundsTest(unittest.TestCase):
    def test_month_or_year_only_books_keep_bounds_like_book_cards(self):
        # Codex, PR #1546: «Eva está dormida» (2026-04) dejaba a su autora sin fechas en la tarjeta.
        self.assertEqual(builder.publication_bounds({'fecha_publicacion_parcial': '2026-04'}), ('2026-04-01', '2026-04-30'))
        self.assertEqual(builder.publication_bounds({'fecha_publicacion_parcial': '2026-12'}), ('2026-12-01', '2026-12-31'))
        self.assertEqual(builder.publication_bounds({'fecha_publicacion_parcial': '2024-02'}), ('2024-02-01', '2024-02-29'))
        self.assertEqual(builder.publication_bounds({'anio_publicacion': 1998}), ('1998-01-01', '1998-12-31'))
        self.assertEqual(builder.publication_bounds({'fecha_publicacion': '2026-03-05'}), ('2026-03-05', '2026-03-05'))
        self.assertIsNone(builder.publication_bounds({}))


class AuthorIndexPagesTest(unittest.TestCase):
    """Páginas /recomendaciones/autores/pagina/N/ generadas (revisión Codex de la PR #1546)."""

    def setUp(self):
        import re
        self.re = re
        self.pages = sorted((ROOT / 'recomendaciones/autores/pagina').glob('*/index.html'))
        if not self.pages:
            self.skipTest('índice de autores en una sola página')

    def test_every_page_carries_the_hub_version(self):
        # hydrate() rechaza las continuaciones cuya versión no coincide con la del índice.
        version = lambda path: self.re.search(r'data-catalogue-version="([^"]+)"', path.read_text(encoding='utf-8'))
        hub = version(ROOT / 'recomendaciones/autores/index.html')
        self.assertIsNotNone(hub)
        for page in self.pages:
            found = version(page)
            self.assertIsNotNone(found, page)
            self.assertEqual(found.group(1), hub.group(1), page)

    def test_site_map_links_every_page(self):
        site_map = (ROOT / 'mapa-del-sitio/index.html').read_text(encoding='utf-8')
        for page in self.pages:
            self.assertIn(f'href="/recomendaciones/autores/pagina/{page.parent.name}/"', site_map)


class AuthorLeadTest(unittest.TestCase):
    """Sin biografía, la entradilla dice quién es el autor (Wikidata) en vez de solo sus géneros (03/12)."""

    def test_wikidata_description_with_years_comes_first(self):
        a = {'nombre': 'Abhijit Banerjee', 'wikidata_descripcion': 'economista indio', 'nacimiento': '1961-02-21'}
        self.assertEqual(builder.author_lead(a, ['economía y empresa'], True, 'x'),
                         'Abhijit Banerjee (1961) es economista indio. En este catálogo, sobre todo economía y empresa.'
                         ' Aquí están sus ediciones con fecha y sello, y los próximos lanzamientos.')
        muerto = {**a, 'fallecimiento': '2020'}
        self.assertTrue(builder.author_lead(muerto, [], True, 'x').startswith('Abhijit Banerjee (1961–2020) fue economista indio.'))

    def test_wikidata_description_without_accents_is_repaired(self):
        # 27/12 (run 52168864370): «escritor ingles» de Wikidata tumbó check-copy-tildes en main.
        a = {'nombre': 'Hilaire Belloc', 'wikidata_descripcion': 'escritor ingles', 'nacimiento': '1870', 'fallecimiento': '1953'}
        self.assertTrue(builder.author_lead(a, [], True, 'x').startswith('Hilaire Belloc (1870–1953) fue escritor inglés.'))

    def test_without_description_keeps_genre_line_and_collectives_the_count(self):
        a = {'nombre': 'Ana Pérez'}
        self.assertTrue(builder.author_lead(a, ['novela'], True, 'x').startswith('Ana Pérez escribe sobre todo novela.'))
        self.assertEqual(builder.author_lead({**a, 'wikidata_descripcion': 'grupo'}, ['novela'], False, 'recuento'), 'recuento')


class BuyButtonTest(unittest.TestCase):
    """El botón de compra dice formato y precio igual en la ficha del libro y en la de autor (08/12)."""

    def setUp(self):
        self.saved = builder.primary_format, builder.main_offer

    def tearDown(self):
        builder.primary_format, builder.main_offer = self.saved

    def test_format_goes_before_the_price(self):
        builder.primary_format = lambda b: 'tapa-blanda'
        builder.main_offer = lambda b, anchor: {'precio_centimos': 1890}
        self.assertEqual(builder.buy_suffix({}, '2026-12-08'), ' · Tapa blanda · ' + builder.money(1890))

    def test_without_price_or_format_says_only_what_is_known(self):
        builder.primary_format = lambda b: 'ebook'
        builder.main_offer = lambda b, anchor: None
        self.assertEqual(builder.buy_suffix({}, '2026-12-08'), ' · Kindle')
        builder.primary_format = lambda b: None
        self.assertEqual(builder.buy_suffix({}, None), '')

    def test_author_page_uses_the_shared_label(self):
        source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        author = source[source.index('def render_author('):source.index('def render_author_filters(')]
        self.assertIn('buy_suffix(b, anchor)', author)


class AmazonAuthorLabelTest(unittest.TestCase):
    """El botón de Amazon dice a dónde lleva: página de autor, ficha de un libro o búsqueda (ronda GPT 10/12)."""

    def setUp(self):
        self.saved = builder.amazon_destination, builder.amazon_asin

    def tearDown(self):
        builder.amazon_destination, builder.amazon_asin = self.saved

    def test_author_page(self):
        self.assertEqual(builder.amazon_author_label({'amazon_autor_id': 'B000000001'}, []), 'Sus libros en Amazon')

    def test_search_fallback(self):
        self.assertEqual(builder.amazon_author_label({'nombre': 'X'}, []), 'Buscar en Amazon')

    def test_labels_fit_the_mobile_header(self):
        # El botón no parte línea: un rótulo más largo que «Sus libros en Amazon» desbordó la cabecera a 320 px con
        # texto al 200 % (reflow de #2048, María Dolores Salmerón).
        source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        body = source.split('def amazon_author_label', 1)[1].split('\ndef ', 1)[0]
        labels = re.findall(r"return '([^']+)'", body)
        self.assertEqual(len(labels), 3, labels)
        self.assertTrue(all(len(t) <= len('Sus libros en Amazon') for t in labels), labels)

    def test_book_fallback_does_not_promise_the_latest(self):
        builder.amazon_destination = lambda b: 'https://www.amazon.es/dp/1234567890'
        builder.amazon_asin = lambda u: '1234567890'
        self.assertEqual(builder.amazon_author_label({'nombre': 'X'}, [{'id': '1'}]), 'Un libro en Amazon')


class EditionDateHtmlTest(unittest.TestCase):
    def test_datetime_keeps_the_precision_of_the_data(self):
        cases = [({'fecha_publicacion': '2027-03-04'}, '2027-03-04'),
                 ({'fecha_publicacion_parcial': '2027-03'}, '2027-03'),
                 ({'anio_publicacion': 2027}, '2027')]
        for book, expected in cases:
            with self.subTest(book=book):
                self.assertIn('<time datetime="' + expected + '">', builder.edition_date_html(book))

    def test_without_date_no_time_element(self):
        self.assertNotIn('<time', builder.edition_date_html({}))


class AuthorCountWordingTest(unittest.TestCase):
    """Recuento: obras sin contar dos veces las próximas, y ancla solo a secciones que existen (ronda GPT 10/12)."""

    def test_render_author_counts_works_once_and_links_existing_sections(self):
        source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        author = source[source.index('def render_author('):source.index('def render_author_filters(')]
        self.assertIn('works=len(group_editions(selected))', author)
        self.assertIn("'#author-upcoming' if coming", author)
        self.assertNotIn('<span id="author-books"></span>', author)


if __name__ == '__main__':
    unittest.main()
