"""D4, tarea 9 (datos estructurados): `aggregateRating` y `review` solo existen en el JSON-LD de una ficha si hay
opiniones propias aprobadas (data/reading-reviews-approved.json), y ninguna cifra de valoración de Amazon (ni de otra
web: Goodreads, etc.) llega al JSON-LD. La nota de Amazon puede verse en las tarjetas (diseño de David), pero Google
pide que el marcado de valoraciones refleje opiniones recogidas por el propio sitio.

Libros sintéticos: nada de la carga real.
"""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / 'scripts/build-reading-catalogue.py'
spec = importlib.util.spec_from_file_location('catalogue_builder_valoracion', BUILDER_PATH)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

TEMPLATE = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
RATING_KEYS = {'aggregateRating', 'review', 'reviews', 'reviewRating', 'ratingValue', 'ratingCount', 'reviewCount'}
# Cifras de Amazon y de Goodreads que no pueden confundirse con nada más de la ficha sintética.
AMAZON_SCORE, AMAZON_COUNT = 4.3, 98765
GOODREADS_SCORE, GOODREADS_COUNT = 3.7, 54321


def synthetic_book(**extra):
    return {'id': 'sint-valoracion', 'titulo': 'Libro sintético de valoraciones', 'autores': ['Autora Sintética'],
            'editorial': 'Sello Inventado', 'edicion': 'Tapa blanda · 2025', 'estado': 'publicado',
            'fecha_actualizacion': '2026-12-01', 'fecha_publicacion': '2025-01-01', 'slug': 'libro-sintetico-valoraciones',
            'isbn13': '9780000000002', 'portada_local': '/assets/reading-covers/sintetico.jpg', 'portada_ancho': 400,
            'portada_alto': 600, 'sinopsis_breve': 'Una sinopsis inventada.', 'descripcion_breve': 'Una sinopsis inventada.',
            'idioma': 'es', 'formatos_compra': [],
            'resenas': [{'titulo': 'Goodreads', 'url': 'https://www.goodreads.com/book/show/1-sintetico'}], **extra}


def review(review_id, score, book):
    return {'review_id': review_id, 'libro_id': book['id'], 'isbn13': book['isbn13'], 'nombre_publico': 'Lectora ' + review_id,
            'puntuacion': score, 'titulo_resena': 'Opinión ' + review_id, 'texto_resena': 'Texto propio ' + review_id,
            'fecha_envio': '2026-12-01'}


def walk(node):
    """Todas las parejas (clave, valor) de un JSON-LD, a cualquier profundidad."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key, value
            yield from walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk(item)


def jsonld_blocks(html):
    return [json.loads(raw) for raw in LD.findall(html)]


class ExternalRatingOutOfJsonLdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        self.originals = {name: getattr(builder, name) for name in ('approved_reviews_for', 'market_payload', 'amazon_ratings')}
        market = {'ratings': [
            {'libro_id': 'sint-valoracion', 'fuente': 'amazon', 'puntuacion': AMAZON_SCORE, 'numero_valoraciones': AMAZON_COUNT,
             'actualizado_en': '2026-12-20'},
            {'libro_id': 'sint-valoracion', 'fuente': 'goodreads', 'puntuacion': GOODREADS_SCORE,
             'numero_valoraciones': GOODREADS_COUNT, 'actualizado_en': '2026-12-20'}]}
        builder.market_payload = lambda root=None: market
        original_ratings = self.originals['amazon_ratings'].__wrapped__
        builder.amazon_ratings = lambda root=None: original_ratings(root)
        original_reviews = self.originals['approved_reviews_for']
        builder.approved_reviews_for = lambda book, root=None: original_reviews(book, self.root)

    def tearDown(self):
        for name, value in self.originals.items():
            setattr(builder, name, value)
        self.tmp.cleanup()

    def write_reviews(self, rows):
        path = self.root / 'data/reading-reviews-approved.json'
        path.write_text(json.dumps({'schema_version': 1, 'reviews': rows}), encoding='utf-8')

    def render(self, book):
        data = {'schema_version': 1, 'categorias': [], 'libro_categorias': [], 'libros': [book]}
        return builder.render_book(data, book, TEMPLATE)

    def assert_no_external_figures(self, blocks):
        text = json.dumps(blocks, ensure_ascii=False)
        for figure in (AMAZON_COUNT, GOODREADS_COUNT):
            self.assertNotIn(str(figure), text, 'un recuento de valoraciones externo llegó al JSON-LD')
        values = [v for k, v in walk(blocks) if k == 'ratingValue']
        for figure in (AMAZON_SCORE, GOODREADS_SCORE):
            self.assertNotIn(figure, values, 'una nota externa llegó al JSON-LD')

    def test_the_synthetic_market_really_has_an_amazon_rating(self):
        # Sin esto el resto podría pasar porque la nota de Amazon no se leyera.
        self.assertEqual(builder.amazon_ratings().get('sint-valoracion'), (AMAZON_SCORE, AMAZON_COUNT))

    def test_without_own_reviews_no_rating_markup_even_with_amazon_rating(self):
        self.write_reviews([])
        blocks = jsonld_blocks(self.render(synthetic_book()))
        self.assertTrue(blocks)
        self.assertFalse({k for k, _ in walk(blocks)} & RATING_KEYS, 'marcado de valoración sin opiniones propias')
        self.assert_no_external_figures(blocks)

    def test_without_reviews_file_no_rating_markup(self):
        blocks = jsonld_blocks(self.render(synthetic_book()))
        self.assertFalse({k for k, _ in walk(blocks)} & RATING_KEYS)

    def test_own_reviews_of_another_book_do_not_count(self):
        other = synthetic_book(id='sint-otro', isbn13='9780000000019')
        self.write_reviews([review('r1', 5, other)])
        blocks = jsonld_blocks(self.render(synthetic_book()))
        self.assertFalse({k for k, _ in walk(blocks)} & RATING_KEYS)

    def test_with_own_reviews_the_rating_is_only_ours(self):
        book = synthetic_book()
        self.write_reviews([review('r1', 5, book), review('r2', 2, book)])
        blocks = jsonld_blocks(self.render(book))
        books = [v for k, v in walk(blocks) if k == '@graph' for v in v if v.get('@type') in ('Book', ['Book', 'Product'])]
        self.assertEqual(len(books), 1)
        node = books[0]
        self.assertEqual(node['aggregateRating'], {'@type': 'AggregateRating', 'ratingValue': 3.5, 'ratingCount': 2,
                                                   'bestRating': 5, 'worstRating': 1})
        self.assertEqual(sorted(r['reviewRating']['ratingValue'] for r in node['review']), [2, 5])
        self.assertEqual({r['author']['name'] for r in node['review']}, {'Lectora r1', 'Lectora r2'})
        self.assertNotIn('reviewCount', node['aggregateRating'])
        self.assert_no_external_figures(blocks)
        # Solo el Book lleva valoración: ni la WebPage ni la ruta de navegación.
        holders = [n for _, v in walk(blocks) for n in (v if isinstance(v, list) else [v])
                   if isinstance(n, dict) and {'aggregateRating', 'review'} & set(n)]
        self.assertEqual(holders, [node])


class RatingSourcesInCodeTest(unittest.TestCase):
    """Guarda estática: el único marcado de valoración sale de las opiniones aprobadas."""

    def test_builder_rating_markup_comes_only_from_approved_reviews(self):
        source = BUILDER_PATH.read_text(encoding='utf-8')
        self.assertEqual(source.count("'aggregateRating'"), 1)
        self.assertEqual(source.count("'@type':'Review'"), 1)
        render = source[source.index('def render_book('):source.index('AUDIENCES=')]
        self.assertIn('reviews=approved_reviews_for(b)', render)
        block = render[render.index('    if reviews:'):]
        self.assertIn("'aggregateRating'", block)
        for external in ('amazon_ratings', 'market_payload', 'stars_line', 'goodreads'):
            self.assertNotIn(external, block)

    def test_no_other_generator_emits_rating_markup(self):
        # reading_goodreads.py solo LEE el de Goodreads; jsonld_reglas.py lo DETECTA (valoracion-en-jsonld), no lo emite.
        allowed = {'build-reading-catalogue.py', 'reading_goodreads.py', 'jsonld_reglas.py'}
        offenders = []
        for path in (ROOT / 'scripts').rglob('*'):
            if path.suffix not in {'.py', '.mjs', '.js', '.cjs'} or path.name in allowed or path.name.startswith('check-'):
                continue
            text = path.read_text(encoding='utf-8', errors='ignore')
            if re.search(r"""['"](?:aggregateRating|AggregateRating)['"]""", text):
                offenders.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(offenders, [])


class MaterializedSiteTest(unittest.TestCase):
    """Sitio construido (si está materializado): fichas con valoración ⊆ fichas con opiniones aprobadas."""

    def test_built_book_pages_only_rate_books_with_approved_reviews(self):
        pages = sorted((ROOT / 'recomendaciones/libros').glob('*/index.html'))
        if not pages:
            self.skipTest('sitio sin materializar')
        path = ROOT / 'data/reading-reviews-approved.json'
        approved = json.loads(path.read_text(encoding='utf-8'))['reviews'] if path.is_file() else []
        counts = {}
        for row in approved:
            counts[row['libro_id']] = counts.get(row['libro_id'], 0) + 1
        rated = {}
        for page in pages:
            for block in jsonld_blocks(page.read_text(encoding='utf-8')):
                for key, value in walk(block):
                    if key == 'aggregateRating':
                        rated[page.parent.name] = value['ratingCount']
        self.assertLessEqual(len(rated), len(counts), f'fichas con aggregateRating sin opiniones propias: {sorted(rated)[:10]}')
        self.assertLessEqual(sum(rated.values()), len(approved))


if __name__ == '__main__':
    unittest.main()
