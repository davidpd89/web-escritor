"""«Por dónde empezar» (D6, 09/12): un solo componente para autor y género.
Autor = ruta numerada si hay más de un paso; género = selección sin orden. El JSON-LD repite el HTML y la ficha del libro
enlaza de vuelta a la sección, en una sola nota."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogue_builder_itinerary', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

ANA = {'nombre': 'Ana Pérez', 'slug': 'ana-perez'}


def book(n, title, authors=('Ana Pérez',), cover=True):
    b = {'id': 'isbn-97884000000' + str(n).zfill(2), 'titulo': title, 'slug': 'libro-' + str(n), 'autores': list(authors), 'edicion': 'Tapa blanda'}
    if cover:
        b.update({'portada_local': '/assets/reading-covers/libro-' + str(n) + '.webp', 'portada_ancho': 300, 'portada_alto': 450})
    return b


def route(*titles):
    return {'por_donde_empezar': [{'titulo': t, 'motivo': 'Motivo para leer ' + t + ' en este punto de la ruta.'} for t in titles]}


class ItineraryRenderTest(unittest.TestCase):
    def test_empty_route_renders_nothing(self):
        self.assertEqual(builder.render_reading_itinerary('empezar', 'Por dónde empezar', []), '')
        self.assertIsNone(builder.itinerary_schema('https://x/', 'por-donde-empezar', 'T', []))

    def test_three_steps_are_numbered_with_progression_labels(self):
        books = [book(1, 'Uno'), book(2, 'Dos'), book(3, 'Tres')]
        steps = builder.author_itinerary_steps(ANA, route('Uno', 'Dos', 'Tres'), books)
        html = builder.render_reading_itinerary('empezar', 'Por dónde empezar a leer a Ana Pérez', steps)
        self.assertIn('<ol class="reading-itinerary__steps">', html)
        for label in ('1 · Empieza aquí', '2 · Continúa con', '3 · Para ir más lejos'):
            self.assertIn('>' + label + '<', html)
        self.assertIn(builder.ITINERARY_NOTE, html)
        self.assertLess(html.index('>Uno<'), html.index('>Dos<'))
        self.assertNotIn('reading-itinerary__author', html)  # mismo autor que la página: no se repite
        self.assertIn('alt=""', html)
        self.assertNotIn('catalogue-buy-link', html)

    def test_single_step_has_no_number_nor_order_note(self):
        steps = builder.author_itinerary_steps(ANA, route('Uno'), [book(1, 'Uno')])
        html = builder.render_reading_itinerary('empezar', 'T', steps)
        self.assertIn('<ul class="reading-itinerary__steps">', html)
        self.assertIn('>Empieza aquí<', html)
        self.assertNotIn('1 · ', html)
        self.assertNotIn(builder.ITINERARY_NOTE, html)

    def test_two_steps_use_two_labels(self):
        steps = builder.author_itinerary_steps(ANA, route('Uno', 'Dos'), [book(1, 'Uno'), book(2, 'Dos')])
        html = builder.render_reading_itinerary('empezar', 'T', steps)
        self.assertIn('>2 · Continúa con<', html)
        self.assertNotIn('Para ir más lejos', html)

    def test_book_outside_catalogue_goes_to_amazon_search_and_says_so(self):
        steps = builder.author_itinerary_steps(ANA, route('Uno', 'Fuera'), [book(1, 'Uno')])
        html = builder.render_reading_itinerary('empezar', 'T', steps)
        self.assertIn('tag=' + builder.AUTHOR_TAG, html)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', html)
        self.assertIn('Sin ficha en nuestro catálogo', html)
        self.assertEqual(html.count('reading-itinerary__placeholder'), 1)

    def test_book_without_cover_keeps_internal_link_and_placeholder(self):
        b = book(1, 'Uno', cover=False)
        html = builder.render_reading_itinerary('empezar', 'T', builder.author_itinerary_steps(ANA, route('Uno'), [b]))
        self.assertIn('href="' + builder.url(b) + '"', html)
        self.assertIn('reading-itinerary__placeholder', html)
        self.assertNotIn('Sin ficha', html)

    def test_coauthored_book_shows_full_authorship(self):
        b = book(1, 'Uno', authors=('Ana Pérez', 'Luis Gómez'))
        html = builder.render_reading_itinerary('empezar', 'T', builder.author_itinerary_steps(ANA, route('Uno'), [b]))
        self.assertIn('class="reading-itinerary__author">Ana Pérez, Luis Gómez<', html)

    def test_text_is_escaped(self):
        b = book(1, 'Uno <b>')
        steps = [(b, 'Uno <b>', 'A & B', 'Motivo con <script>', None)]
        html = builder.render_reading_itinerary('genre-start', 'T', steps, ordered=False)
        self.assertNotIn('<script>', html)
        self.assertIn('Uno &lt;b&gt;', html)
        self.assertIn('A &amp; B', html)

    def test_selection_is_unordered_in_html_and_schema(self):
        books = [book(n, 'L' + str(n)) for n in range(1, 7)]
        steps = [(b, b['titulo'], 'Autora', 'Motivo suficiente.', None) for b in books]
        html = builder.render_reading_itinerary('genre-start', 'T', steps, ordered=False, intro='Una selección.')
        self.assertIn('<ul class="reading-itinerary__steps">', html)
        self.assertNotIn('reading-itinerary__label', html)
        schema = builder.itinerary_schema('https://x/g/', 'por-donde-empezar', 'T', steps, ordered=False)
        self.assertEqual(schema['itemListOrder'], 'https://schema.org/ItemListUnordered')
        self.assertTrue(all('position' not in x for x in schema['itemListElement']))

    def test_schema_matches_html_order_and_skips_books_without_page(self):
        books = [book(1, 'Uno'), book(3, 'Tres')]
        steps = builder.author_itinerary_steps(ANA, route('Uno', 'Fuera', 'Tres'), books)
        html = builder.render_reading_itinerary('empezar', 'T', steps)
        schema = builder.itinerary_schema('https://x/a/', 'por-donde-empezar', 'T', steps)
        ids = [x['item']['@id'] for x in schema['itemListElement']]
        self.assertEqual(ids, [builder.SITE + builder.url(b) + '#book' for b in books])
        self.assertEqual([x['position'] for x in schema['itemListElement']], [1, 2])
        self.assertLess(html.index(builder.url(books[0])), html.index(builder.url(books[1])))
        self.assertEqual(schema['@id'], 'https://x/a/#por-donde-empezar')

    def test_render_is_deterministic(self):
        steps = builder.author_itinerary_steps(ANA, route('Uno', 'Dos'), [book(1, 'Uno'), book(2, 'Dos')])
        self.assertEqual(builder.render_reading_itinerary('empezar', 'T', steps), builder.render_reading_itinerary('empezar', 'T', steps))


class ItineraryMentionTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(builder.AUTHOR_TEXTS)
        builder.AUTHOR_TEXTS.clear()
        builder.AUTHOR_TEXTS['ana-perez'] = route('Uno', 'Dos', 'Tres')

    def tearDown(self):
        builder.AUTHOR_TEXTS.clear()
        builder.AUTHOR_TEXTS.update(self.saved)

    def mention(self, b, genres=()):
        with mock.patch.object(builder, 'genre_pick_index', lambda _d: {b['id']: list(genres)}):
            return builder.itinerary_mention({}, b, [ANA])

    def test_first_step_links_to_the_author_section(self):
        html = self.mention(book(1, 'Uno'))
        self.assertIn('nuestra primera recomendación para empezar a leer a <a href="/recomendaciones/autores/ana-perez/#empezar">', html)

    def test_other_editions_of_the_same_work_also_get_it(self):
        self.assertIn('el paso 2 de nuestra ruta', self.mention(book(9, 'Dos (Edición especial)')))

    def test_author_and_genre_are_joined_in_one_note(self):
        html = self.mention(book(1, 'Uno'), [{'id': 'g1', 'slug': 'fantasia', 'nombre': 'Fantasía'}])
        self.assertEqual(html.count('class="reading-itinerary-mention"'), 1)
        self.assertIn(' y una de nuestras elecciones para empezar con <a href="' + builder.GENRES_BASE + 'fantasia/#genre-start">fantasía</a>', html)

    def test_book_outside_any_route_has_no_note(self):
        self.assertEqual(self.mention(book(4, 'Otro')), '')


if __name__ == '__main__':
    unittest.main()
