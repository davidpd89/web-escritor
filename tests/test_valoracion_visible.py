"""D4, tarea 9 (parte visible, diseño aprobado por David el 23/12): la nota de Amazon se ve en la tarjeta (estrellas,
nota y «(N valoraciones)» bajo el autor) y en la ficha (bloque junto al botón de compra y una pregunta al final), solo
si el dato tiene 30 días o menos, siempre con número y fecha, y nunca en el JSON-LD.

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
                self.assertEqual(builder.stars_line(b), '')
                html = self.render(b)
                self.assertNotIn('catalogue-amazon-rating', html)
                self.assertNotIn('Qué opinan los lectores', html)
                self.assertNotIn('98.765', html)

    def test_card_stars_under_author_with_number(self):
        line = builder.stars_line(book())
        self.assertIn('4,3 (98.765 valoraciones)', line)
        self.assertIn('dato del 20/12/2026', line)
        self.assertIn('(1 valoración)', builder.stars_line(book('sint-limite')))
        src = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn('<p class="catalogue-author">{author_links(b)}</p>{stars_line(b)}', src)
        css = (ROOT / 'assets/reading-catalogue.css').read_text(encoding='utf-8')
        self.assertRegex(css, r"catalogue-rating-line__fill::before\{content:'★★★★★';color:#B99A63;\}")

    def test_detail_block_next_to_buy_with_number_date_and_affiliate_link(self):
        html = self.render(book())
        block = re.search(r'<div class="catalogue-amazon-rating">(.*?)</div>', html, re.S)
        self.assertTrue(block, 'falta el bloque de la nota en la ficha')
        block = block.group(1)
        self.assertIn('<strong>4,3</strong>', block)
        self.assertIn('de 5 en Amazon', block)
        self.assertIn('98.765 valoraciones · dato del 20/12/2026', block)
        link = re.search(r'<a [^>]*class="catalogue-amazon-rating__link"[^>]*>', block).group(0)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', link)
        self.assertIn('tag=davidporto-21', link)
        self.assertIn('#customerReviews', link)
        self.assertIn('Leer las valoraciones en Amazon', block)
        self.assertLess(html.index('</header>'), html.index('catalogue-amazon-rating'))
        self.assertLess(html.index('catalogue-amazon-rating'), html.index('data-catalogue-description'))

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
