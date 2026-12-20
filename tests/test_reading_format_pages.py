"""Páginas por formato (/recomendaciones/kindle/ y /recomendaciones/audiolibros/) y barra de vistas del catálogo
(20/12): cada enlace a Amazon lleva el tag de afiliado y rel sponsored; los audiolibros abren la prueba de Audible
desde el título (mfpdp) y Kindle ofrece la prueba de Kindle Unlimited; la barra es un conmutador accesible."""
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402
spec = importlib.util.spec_from_file_location('catalogue_builder_formats_pages', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

AMAZON = re.compile(r'<a [^>]*href="(https://www\.amazon\.es/[^"]*)"[^>]*>')


class FormatPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)  # sin validate: no exige portadas locales
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.pages = {f: builder.render_format_page(f, cls.books, cls.data, cls.template) for f in builder.FORMAT_PAGES}

    def test_both_pages_exist_with_canonical_and_three_schema_nodes(self):
        for f, meta in builder.FORMAT_PAGES.items():
            html = self.pages[f]
            self.assertTrue(html, f'{f}: el catálogo tiene libros en ese formato y la página debe salir')
            self.assertIn('<link rel="canonical" href="' + builder.SITE + meta['url'] + '">', html)
            self.assertEqual(html.count('<h1'), 1)
            nodes = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])['@graph']
            self.assertEqual([n['@type'] for n in nodes], ['CollectionPage', 'ItemList', 'BreadcrumbList'])
            self.assertEqual(nodes[1]['numberOfItems'], len(nodes[1]['itemListElement']))
            self.assertLessEqual(nodes[1]['numberOfItems'], 2 * builder.FORMAT_PAGE_LIMIT)
            self.assertIn('/recomendaciones/#formato=' + f + '&amp;estado=todos', html)

    def test_every_amazon_link_carries_tag_and_sponsored_rel(self):
        for f, html in self.pages.items():
            links = AMAZON.findall(html)
            self.assertTrue(links, f'{f}: sin enlaces a Amazon')
            for tag in re.findall(r'<a [^>]*href="https://www\.amazon\.es/[^"]*"[^>]*>', html):
                self.assertIn('tag=davidporto-21', tag, tag[:160])
                self.assertIn('rel="sponsored', tag, tag[:160])
                self.assertIn('target="_blank"', tag)

    def test_audiobook_page_opens_audible_trial_and_kindle_page_offers_ku(self):
        audio, kindle = self.pages['audiolibro'], self.pages['ebook']
        self.assertIn('data-gc="audible-prueba-pagina"', audio)
        self.assertIn(builder.esc(builder.AUDIBLE_TRIAL + '&tag=davidporto-21'), audio)
        self.assertIn(builder.esc(builder.TRIAL_NOTICE), audio)
        # Libros ya publicados con precio: prueba de Audible desde el título y, debajo, la compra directa.
        if 'audible-prueba-pagina-libro' in audio:
            self.assertIn('/hz/audible/mlp/mfpdp/', audio)
            self.assertEqual(audio.count('data-gc="audible-prueba-pagina-libro"'), audio.count('data-gc="audiolibro-compra-pagina-libro"'))
        self.assertIn('data-gc="kindle-unlimited-prueba-pagina"', kindle)
        self.assertIn('/kindle-dbs/hz/signup?tag=davidporto-21', kindle)
        self.assertNotIn('mfpdp', kindle)
        self.assertIn('data-gc="kindle-compra-pagina-libro"', kindle)

    def test_upcoming_books_never_get_a_price_or_the_audible_trial(self):
        # Código, no datos: un libro sintético con precio en los dos formatos (los datos reales los cubre la puerta).
        book = {'titulo': 'Libro de prueba'}
        for f, asin in (('audiolibro', 'B0AAAAAAAA'), ('ebook', 'B0BBBBBBBB')):
            offer = {'formato': f, 'precio_centimos': 1299, 'url': 'https://www.amazon.es/dp/' + asin + '?tag=davidporto-21'}
            upcoming = builder._format_action(book, f, offer, True)
            self.assertNotIn('mfpdp', upcoming)
            self.assertNotIn('€', upcoming)
            published = builder._format_action(book, f, offer, False)
            self.assertIn('€', published)
            self.assertEqual('mfpdp' in published, f == 'audiolibro')

    def test_pages_are_linked_from_catalogue_llms_and_map(self):
        hub = builder.render_hub(self.data, self.books, self.template)
        bar = re.search(r'<nav class="catalogue-views"[^>]*>(.*?)</nav>', hub, re.S)[1]
        self.assertRegex(bar, r'<a href="#estado=todos" role="switch" aria-checked="false" data-catalogue-view="todos" data-catalogue-toggle')
        self.assertIn('Incluir próximamente', bar)
        for meta in builder.FORMAT_PAGES.values():
            self.assertIn('href="' + meta['url'] + '"', bar)
        for gone in ('>Ya publicados<', '>Novedades<', '>Próximamente<', '>Todos<'):
            self.assertNotIn(gone, bar)
        for name in ('scripts/ci_content_lane.py', 'scripts/publish-reading-refresh.py'):
            text = (ROOT / name).read_text(encoding='utf-8')
            for meta in builder.FORMAT_PAGES.values():
                self.assertIn(meta['url'].lstrip('/') + 'index.html', text, name)


if __name__ == '__main__':
    unittest.main()
