"""Vistas por formato (/recomendaciones/kindle/ y /recomendaciones/audiolibros/, 20/12): son el catálogo con el filtro
«Formato» marcado y URL propia, no una lista aparte. Mismas tarjetas que el catálogo, solo libros de ese formato, botones
de la barra que filtran igual que la casilla, y una cabecera con la prueba gratis y la compra directa; cada enlace a
Amazon lleva el tag de afiliado y rel sponsored."""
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

AMAZON_TAG = re.compile(r'<a [^>]*href="https://www\.amazon\.es/[^"]*"[^>]*>')

BUSQUEDA_GENERICA = re.compile(r'amazon\.es/s\?(?!k=97[89]\d{10}(?:&|"))')

class FormatPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)  # sin validate: no exige portadas locales
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.ctx = builder.hub_context(cls.data, cls.books)
        cls.hub = builder.render_hub(cls.data, cls.books, cls.template, 1, cls.ctx)
        cls.pages = {f: builder.render_hub(cls.data, cls.books, cls.template, 1, cls.ctx, f) for f in builder.FORMAT_PAGES}

    def root(self, html):
        return re.search(r'<main [^>]*data-reading-catalogue[^>]*>', html)[0]

    def test_view_is_the_catalogue_filtered_by_format(self):
        for f, meta in builder.FORMAT_PAGES.items():
            html = self.pages[f]
            self.assertIn('<link rel="canonical" href="' + builder.SITE + meta['url'] + '">', html)
            self.assertEqual(html.count('<h1'), 1)
            self.assertIn('<h1>' + meta['heading'] + '</h1>', html)
            root = self.root(html)
            self.assertIn(f'data-format-mode="{f}"', root)
            self.assertIn(f'data-catalogue-format-page="{f}"', root)
            self.assertIn(f'data-catalogue-page-count="{self.ctx["page_count"]}"', root)
            # Mismo índice y versión que el catálogo: el JS hidrata con los mismos datos y filtra igual.
            self.assertIn(f'data-catalogue-version="{self.ctx["version"]}"', root)
            self.assertIn(f'data-catalogue-total="{len(self.ctx["books"])}"', root)
            # La casilla del formato llega marcada; las demás no.
            self.assertIn(f'id="formato={f}" name="formato" value="{f}" data-facet="formato" checked>', html)
            self.assertEqual(html.count('data-facet="formato" checked'), 1)
            # Solo libros de ese formato, en el orden del catálogo y con las mismas tarjetas.
            ids = re.findall(r'<li class="catalogue-card" [^>]*data-book-id="([^"]+)"', html)
            expected = [b['id'] for b in self.ctx['books'] if f in builder.book_formats(b)][:builder.CATALOGUE_PAGE_SIZE]
            self.assertEqual(ids, expected)
            for formats in re.findall(r'<li class="catalogue-card" [^>]*data-formats="([^"]*)"', html):
                self.assertIn(f, formats.split())
            self.assertNotIn('data-catalogue-static-pagination', html)
            nodes = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
            self.assertEqual(nodes[0]['@id'], builder.SITE + meta['url'])
            crumbs = next(n for n in nodes if n.get('@type') == 'BreadcrumbList')
            self.assertEqual(crumbs['itemListElement'][-1]['name'], meta['name'])

    def test_routes_buttons_and_intro_are_shared_by_hub_and_views(self):
        for html, current in [(self.hub, None)] + [(self.pages[f], f) for f in builder.FORMAT_PAGES]:
            routes = json.loads(builder.html.unescape(re.search(r'data-catalogue-format-routes="([^"]*)"', self.root(html))[1]))
            self.assertEqual(routes['']['url'], '/recomendaciones/')
            bar = re.search(r'<nav class="catalogue-views"[^>]*>(.*?)</nav>', html, re.S)[1]
            self.assertRegex(bar, r'<a href="#estado=todos" role="switch" aria-checked="false" data-catalogue-view="todos" data-catalogue-toggle')
            for f, meta in builder.FORMAT_PAGES.items():
                self.assertEqual(routes[f]['url'], meta['url'])
                # El botón pulsado sale de la vista (vuelve al catálogo completo); el otro entra en su formato.
                target = '/recomendaciones/' if f == current else meta['url']
                self.assertIn(f'href="{target}" role="button" aria-pressed="{"true" if f == current else "false"}" data-format-view="{f}"', bar)
                intro = re.search(rf'<div class="catalogue-aviso catalogue-aviso--(?:ku|audible)" data-format-intro="{f}"( hidden)?>', html)
                self.assertEqual(bool(intro[1]), f != current)
            for gone in ('>Ya publicados<', '>Novedades<', '>Próximamente<', '>Todos<'):
                self.assertNotIn(gone, bar)

    def test_every_amazon_link_carries_tag_and_sponsored_rel(self):
        for f, html in self.pages.items():
            links = AMAZON_TAG.findall(html)
            self.assertTrue(links, f'{f}: sin enlaces a Amazon')
            for tag in links:
                self.assertIn('tag=davidporto-21', tag, tag[:160])
                self.assertIn('rel="sponsored', tag, tag[:160])
                self.assertIn('target="_blank"', tag)
                # Buscar por el ISBN exacto vale: es la tapa de esta edición sin precio comprobado (format_box). Prohibirlo
                # apartó un libro y aplazó 4.126 altas (26/12, carga 51978026376). La búsqueda genérica sigue prohibida.
                self.assertNotRegex(tag, BUSQUEDA_GENERICA)

    def test_solo_se_admite_buscar_por_el_isbn_exacto(self):
        self.assertNotRegex('href="https://www.amazon.es/s?k=9781919155074&amp;tag=davidporto-21"', BUSQUEDA_GENERICA)
        for mala in ('s?k=novela+negra&amp;tag=x', 's?i=stripbooks&amp;rh=n', 's?k=978191915507&amp;tag=x', 's?k=9781919155074+kindle'):
            self.assertRegex(f'href="https://www.amazon.es/{mala}"', BUSQUEDA_GENERICA)

    def test_intro_offers_trial_first_then_direct_purchase(self):
        kindle = re.search(r'data-format-intro="ebook">(.*?</a></div><a .*?</a>)</div>', self.pages['ebook'], re.S)[1]
        audio = re.search(r'data-format-intro="audiolibro">(.*?</a></div><a .*?</a>)</div>', self.pages['audiolibro'], re.S)[1]
        self.assertIn('/kindle-dbs/hz/signup?tag=davidporto-21', kindle)
        self.assertIn('data-gc="kindle-unlimited-prueba-vista"', kindle)
        self.assertRegex(audio, r'/hz/audible/mlp/mfpdp/[A-Z0-9]{10}\?actionCode=AMSTM1450129210001&amp;tag=davidporto-21')
        self.assertIn('Pruébalo gratis 30 días', audio)
        self.assertNotIn('30 días', kindle)  # la duración de Kindle la cambia Amazon
        self.assertIn('data-gc="audible-prueba-vista"', audio)
        self.assertIn('data-gc="telegram-canal-kindle"', kindle)
        self.assertIn('data-gc="telegram-canal-audiolibros"', audio)
        for block in (kindle, audio):
            # 27/12 (David): sin la línea «Publicidad · Enlace de afiliado…»; la renovación, en el nombre del botón, y la
            # afiliación, solo en el aviso legal y en la política, enlazados en el pie.
            self.assertNotIn('Publicidad', block)
            self.assertIn('comprarlos? Pulsa el precio', block)
            self.assertIn('se renueva de pago', block)
        for page in (self.hub, *self.pages.values()):
            self.assertNotIn('comisión', page)
            self.assertNotIn('son de afiliado', page)
        legal = (ROOT / 'aviso-legal.html').read_text(encoding='utf-8')
        for dato in ('Amazon', 'Viator', 'pasan a ser de pago', 'comisión'):
            self.assertIn(dato, legal)

    def test_cells_are_tagged_with_their_format_and_audio_keeps_the_purchase(self):
        offer = {'formato': 'audiolibro', 'precio_centimos': 1299, 'url': 'https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21'}
        book = {'id': 'x', 'titulo': 'Libro de prueba', 'formatos_compra': [offer,
                {'formato': 'ebook', 'precio_centimos': 599, 'url': 'https://www.amazon.es/dp/B0BBBBBBBB?tag=davidporto-21'}]}
        for compact in (True, False):
            box = builder.format_box(book, compact=compact)
            self.assertIn('<li data-cell-format="ebook">', box)
            self.assertIn('<li data-cell-format="audiolibro">', box)
            audio = re.search(r'<li data-cell-format="audiolibro">.*?</li>', box, re.S)[0]
            self.assertIn('12,99', audio)
            if compact:  # la casilla abre la prueba de Audible y guarda la compra para la vista Audiolibros
                self.assertIn('data-buy-href="https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21', audio)
                self.assertIn('data-buy-price="12,99', audio)
            else:  # en la ficha la casilla compra y la prueba tiene su propio botón (26/12)
                self.assertIn('href="https://www.amazon.es/dp/B0AAAAAAAA?tag=davidporto-21', audio)
                self.assertNotIn('/hz/audible/', audio)
                self.assertIn('data-gc="audible-prueba-casilla-ficha"', box)
        self.assertIn('id="formatos"', builder.format_box(book))

    def test_views_are_linked_from_llms_map_and_publish_lists(self):
        for name in ('scripts/ci_content_lane.py', 'scripts/publish-reading-refresh.py'):
            text = (ROOT / name).read_text(encoding='utf-8')
            for meta in builder.FORMAT_PAGES.values():
                self.assertIn(meta['url'].lstrip('/') + 'index.html', text, name)


if __name__ == '__main__':
    unittest.main()
