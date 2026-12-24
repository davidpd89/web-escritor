"""D4, tarea 9 (parte visible, diseño aprobado por David el 23/12): la nota de Amazon se ve en la tarjeta (estrellas,
nota y número a la derecha de la fecha, David 24/12) y en la ficha (cinco estrellas entre el autor y la editorial, en
lugar del enlace a Goodreads, y una pregunta al final), solo si el dato tiene 30 días o menos y nunca en el JSON-LD.

Contratos sintéticos: dato viejo = no sale; sin número = no sale; nada de la nota en aggregateRating ni en el JSON-LD.
Libros y mercado inventados: nada de la carga real.
"""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogue_builder_valoracion_visible', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

TEMPLATE = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
HOY = '2026-12-23'
SCORE, COUNT = 4.3, 98765
REVIEWS_URL = 'https://www.amazon.es/dp/8400000001?tag=davidporto-21#customerReviews'


def book(book_id='sint-vigente'):
    return {'id': book_id, 'titulo': 'Libro sintético visible', 'autores': ['Autora Sintética'],
            'editorial': 'Sello Inventado', 'edicion': 'Tapa blanda · 2025', 'estado': 'publicado',
            'fecha_actualizacion': '2026-12-01', 'fecha_publicacion': '2025-01-01', 'slug': book_id,
            'isbn13': '9780000000002', 'portada_local': '/assets/reading-covers/sintetico.jpg', 'portada_ancho': 400,
            'portada_alto': 600, 'sinopsis_breve': 'Una sinopsis inventada.', 'descripcion_breve': 'Una sinopsis inventada.',
            'idioma': 'es', 'formatos_compra': []}


def rating(book_id, when, score=SCORE, count=COUNT, **extra):
    return {'libro_id': book_id, 'fuente': 'amazon', 'puntuacion': score, 'numero_valoraciones': count,
            'actualizado_en': when, 'url': REVIEWS_URL, **extra}


MARKET = {'ratings': [
    rating('sint-vigente', '2026-11-01T00:00:00Z', score=3.1, count=7),   # más vieja: la última manda
    rating('sint-vigente', '2026-12-20T00:00:00Z'),
    rating('sint-limite', '2026-11-23T00:00:00Z', count=1),             # 30 días justos: sale
    rating('sint-viejo', '2026-11-22T00:00:00Z'),                        # 31 días: no sale
    rating('sint-sin-numero', '2026-12-20T00:00:00Z', count=None),
    rating('sint-cero', '2026-12-20T00:00:00Z', count=0),
    rating('sint-sin-fecha', ''),
    rating('sint-futuro', '2026-12-30T00:00:00Z'),
    {'libro_id': 'sint-goodreads', 'fuente': 'goodreads', 'puntuacion': SCORE, 'numero_valoraciones': COUNT,
     'actualizado_en': '2026-12-20T00:00:00Z'},
]}
HIDDEN = ('sint-viejo', 'sint-sin-numero', 'sint-cero', 'sint-sin-fecha', 'sint-futuro', 'sint-goodreads', 'sin-datos')


def walk(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


class VisibleAmazonRating(unittest.TestCase):
    def setUp(self):
        self.originals = {name: getattr(builder, name) for name in ('market_payload', 'amazon_ratings_dated', 'approved_reviews_for', 'HOY')}
        builder.market_payload = lambda root=None: MARKET
        dated = self.originals['amazon_ratings_dated'].__wrapped__
        builder.amazon_ratings_dated = lambda root=None: dated(root)
        builder.approved_reviews_for = lambda b, root=None: []
        builder.HOY = HOY

    def tearDown(self):
        for name, value in self.originals.items():
            setattr(builder, name, value)

    def render(self, b):
        data = {'schema_version': 1, 'categorias': [], 'libro_categorias': [], 'libros': [b]}
        return builder.render_book(data, b, TEMPLATE)

    def test_fresh_rating_is_the_latest_and_within_30_days(self):
        self.assertEqual(builder.amazon_rating_fresh(book()), (SCORE, COUNT, '2026-12-20', REVIEWS_URL))
        self.assertIsNotNone(builder.amazon_rating_fresh(book('sint-limite')))

    def test_old_rating_or_without_number_does_not_show(self):
        for book_id in HIDDEN:
            with self.subTest(book_id):
                b = book(book_id)
                self.assertIsNone(builder.amazon_rating_fresh(b))
                self.assertEqual(builder.card_rating(b), '')
                html = self.render(b)
                self.assertNotIn('catalogue-rating-line', html)
                self.assertNotIn('Qué opinan los lectores', html)
                self.assertNotIn('98.765', html)

    def test_card_rating_on_the_date_line(self):
        line = builder.card_rating(book())
        self.assertIn('4,3 (98K)', line)
        self.assertEqual(line.count('★'), 1)
        self.assertIn('4,3 de 5 estrellas en Amazon, 98.765 valoraciones, dato del 20/12/2026', line)
        self.assertIn('(1)', builder.card_rating(book('sint-limite')))
        card = builder.book_card(book(), [], HOY)
        when = re.search(r'<p class="eyebrow catalogue-when">(.*?)</p>', card, re.S).group(1)
        self.assertLess(when.index('</time>'), when.index('catalogue-card-rating'))
        self.assertIn('data-corta="1 ene 2025">1 de enero de 2025</time>', when)
        self.assertNotIn('catalogue-card-rating', builder.book_card(book('sint-viejo'), [], HOY))

    def test_votes_from_a_thousand_are_shortened_downwards(self):
        self.assertEqual([builder.votos_cortos(n) for n in (1, 999, 1000, 1999, 2000, 28300)], ['1', '999', '1K', '1K', '2K', '28K'])

    def test_short_date_of_the_narrow_card(self):
        for fecha, corta in (({'fecha_publicacion': '2026-09-30'}, '30 sep 2026'), ({'fecha_publicacion_parcial': '2027-05'}, 'may 2027'),
                             ({'anio_publicacion': 1998}, '1998')):
            self.assertEqual(builder.fecha_corta(fecha), corta)

    def test_detail_stars_between_author_and_publisher_with_affiliate_link(self):
        html = self.render(book())
        line = re.search(r'<p class="catalogue-rating-line">(.*?)</p>', html, re.S)
        self.assertTrue(line, 'falta la nota en la ficha')
        line = line.group(1)
        self.assertIn('data-half="9"', line)
        self.assertIn('4,3<span class="sr-only"> de 5 en Amazon, dato del 20/12/2026</span> (98.765<span class="sr-only"> valoraciones</span>)', line)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', line)
        self.assertIn('tag=davidporto-21', line)
        self.assertIn('#customerReviews', line)
        self.assertNotIn('style=', line)  # CSP sin 'unsafe-inline'
        self.assertLess(html.index('<p class="catalogue-author">'), html.index('catalogue-rating-line'))
        self.assertLess(html.index('catalogue-rating-line'), html.index('<p class="catalogue-byline"'))
        self.assertNotIn('data-rating-book', html)  # la caja que el navegador rellenaba con Goodreads

    def test_faq_at_the_end_with_number_and_date(self):
        html = self.render(book())
        self.assertIn('<details class="catalogue-details"><summary>¿Qué opinan los lectores de Libro sintético visible?</summary>'
                      '<p>Tiene una nota media de 4,3 sobre 5 en Amazon, con 98.765 valoraciones (dato del 20/12/2026).</p></details>', html)
        self.assertLess(html.index('Más datos de la edición'), html.index('Qué opinan los lectores'))

    def test_no_amazon_figure_in_jsonld(self):
        blocks = [json.loads(raw) for raw in LD.findall(self.render(book()))]
        self.assertTrue(blocks)
        keys = {k for k, _ in walk(blocks)}
        self.assertFalse(keys & {'aggregateRating', 'review', 'reviewRating', 'ratingValue', 'ratingCount', 'reviewCount'})
        text = json.dumps(blocks, ensure_ascii=False)
        for figure in ('98765', '98.765', '4,3', 'Qué opinan los lectores'):
            self.assertNotIn(figure, text)

    def test_jsonld_rating_block_never_reads_amazon(self):
        src = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        render = src[src.index('def render_book('):src.index('AUDIENCES=')]
        tail = render[render.index('    if reviews:'):]
        for name in ('amazon_rating_fresh', 'amazon_ratings_dated', 'book_faq', 'rating_facts'):
            self.assertNotIn(name, tail)


if __name__ == '__main__':
    unittest.main()
