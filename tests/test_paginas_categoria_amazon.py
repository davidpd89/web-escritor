"""Páginas SEO por categoría de Amazon (David, 23/12/2026): /recomendaciones/categorias/<tipo>/[<género>/].

Contrato:
- página propia solo con `minimo_libros` libros publicados y `minimo_autores` autores (config/categorias-amazon-seo.json);
  con menos, ni página, ni entrada en el registro, ni URL en el sitemap (la que bajó del mínimo sale noindex);
- sin URL nueva si ya hay un género propio con la misma intención (por equivalencia explícita o por el mismo nombre,
  salvo en los tipos de `sin_equivalencia_por_nombre`): se enlaza a /recomendaciones/generos/<slug>/;
- las categorías de `excluir` (Universitarios, Sociedad…) no tienen página aunque pasen el mínimo;
- JSON-LD con CollectionPage, ItemList (la misma lista que el HTML, en el mismo orden) y BreadcrumbList; sin FAQPage;
- title de 75 caracteres o menos (si no, render_detail_page lo recorta con un hash) y la intro con la cifra real.
Libros sintéticos: se copia la forma de una ficha publicada y se cambian título, ISBN, autoría y fecha; las rutas de
Amazon y los géneros con página se sustituyen por unos de prueba.
"""
import copy
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

spec = importlib.util.spec_from_file_location('catalogue_builder_categorias', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec = importlib.util.spec_from_file_location('build_sitemap_categorias', ROOT / 'scripts/build-sitemap.py')
sitemap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sitemap)

CFG = builder.category_config()
MIN = CFG['minimo_libros']


def isbn13(n):
    base = '978998' + f'{n:06d}'
    check = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base)) % 10) % 10
    return base + str(check)


# Rutas de prueba: (grande, tipo, nº de libros, nº de autores). Nombres como los de Amazon.
GRANDES = [('novela', 'Novela'), ('comic-y-manga', 'Cómic y manga'), ('estudio-y-trabajo', 'Estudio y trabajo')]
TIPOS = {'gen-grande': 'Género grande', 'gen-corto': 'Género corto', 'gen-pocos-autores': 'Pocos autores',
         'fantasia': 'Fantasía', 'historica': 'Histórica', 'terror': 'Terror', 'universitarios': 'Universitarios'}
PLAN = [('novela', 'gen-grande', MIN + 5, 8), ('novela', 'gen-corto', MIN - 1, 8), ('novela', 'gen-pocos-autores', MIN, CFG['minimo_autores'] - 1),
        ('novela', 'fantasia', MIN + 2, 8), ('novela', 'historica', MIN + 2, 8), ('comic-y-manga', 'terror', MIN + 1, 6),
        ('estudio-y-trabajo', 'universitarios', MIN + 3, 9)]


class PaginasCategoriaAmazonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        real = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.meta = {k: v for k, v in real.items() if k != 'libros'}
        cls.shape = next(b for b in real['libros'] if b['estado'] == 'publicado' and b.get('idioma') == 'es'
                         and b.get('fecha_publicacion', '9999') < '2026-01-01')
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        books, values, index = [], [], {}
        n = 0
        for grande, tipo, count, authors in PLAN:
            index[(grande, tipo)] = len(values)
            values.append({'grande': [grande], 'tipo': [tipo], 'gen': ['sub-' + tipo], 'sub': []})
            for i in range(count):
                n += 1
                isbn = isbn13(n)
                b = copy.deepcopy(cls.shape)
                title = f'{TIPOS[tipo]} {i + 1}'
                fecha = f'2025-{1 + i % 12:02d}-{1 + i % 27:02d}'
                b.update({'id': 'isbn-' + isbn, 'isbn13': isbn, 'slug': builder.slugify(title) + '-' + isbn, 'titulo': title,
                          'autores': [f'Firma {tipo} {i % authors}'], 'fecha_publicacion': fecha, 'anio_publicacion': 2025,
                          'fecha_actualizacion': '2026-12-01'})
                b['_ruta'] = (grande, tipo)
                books.append(b)
        cls.books = books
        cls.routes = {'names': {'grande': GRANDES, 'tipo': sorted(TIPOS.items()), 'gen': sorted(('sub-' + t, 'Sub ' + n) for t, n in TIPOS.items()), 'sub': []},
                      'values': values, 'routes': [], 'books': {b['id']: [index[b.pop('_ruta')]] for b in books}, 'order': {}}
        # Géneros propios con página: «Fantasía» (mismo nombre), «Novela histórica» (equivalencia explícita) y «Terror».
        cls.hubs = [({'id': s, 'slug': s, 'nombre': nm, 'tipo': 'genero'}, []) for s, nm in
                    (('fantasia', 'Fantasía'), (CFG['equivalentes']['novela/historica'], 'Novela histórica'), ('terror', 'Terror'))]

    def setUp(self):
        patches = [mock.patch.object(builder, 'amazon_routes', lambda: self.routes),
                   mock.patch.object(builder, 'genre_hubs', lambda data, books: self.hubs)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.data = {**self.meta, 'libros': self.books}

    def tree(self):
        return {n['key']: n for t in builder.amazon_categories(self.data, self.books) for n in [t] + t['generos']}

    def pages(self):
        return builder.category_pages(self.data, self.books)

    def test_threshold_of_books_and_authors(self):
        nodes = self.tree()
        # «comic-y-manga» tiene equivalencia explícita con un género que aquí no tiene página: entonces sí la tiene.
        self.assertEqual({c['key'] for c in self.pages()}, {'novela', 'novela/gen-grande', 'comic-y-manga', 'comic-y-manga/terror', 'estudio-y-trabajo'})
        self.assertTrue(nodes['novela/gen-grande']['page'])
        self.assertEqual(nodes['novela/gen-grande']['link'], '/recomendaciones/categorias/novela/gen-grande/')
        self.assertFalse(nodes['novela/gen-corto']['page'])  # MIN - 1 libros
        self.assertFalse(nodes['novela/gen-pocos-autores']['page'])  # MIN libros, pocos autores
        self.assertEqual(nodes['novela/gen-corto']['link'], '/recomendaciones/#grande=novela&tipo=gen-corto')

    def test_existing_genre_page_is_linked_not_duplicated(self):
        nodes = self.tree()
        self.assertFalse(nodes['novela/fantasia']['page'])  # mismo nombre que un género con página
        self.assertEqual(nodes['novela/fantasia']['link'], '/recomendaciones/generos/fantasia/')
        self.assertFalse(nodes['novela/historica']['page'])  # equivalencia explícita
        self.assertEqual(nodes['novela/historica']['link'], builder.genre_url(self.hubs[1][0]))
        self.assertEqual(nodes['novela/historica']['title'], 'Libros de novela histórica')
        self.assertTrue(nodes['comic-y-manga/terror']['page'])  # «cómics de terror» no es «libros de terror»
        self.assertFalse(nodes['estudio-y-trabajo/universitarios']['page'])  # excluida aunque pase el mínimo
        urls = {c['link'] for c in self.pages()}
        self.assertFalse([u for u in urls if '/fantasia/' in u or '/historica/' in u or '/universitarios/' in u])

    def json_ld(self, html):
        return [n for g in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
                for n in json.loads(g).get('@graph', [json.loads(g)])]

    def test_page_html_schema_and_title(self):
        for c in self.pages():
            html = builder.render_category(c, self.data, self.books, self.template)
            nodes = self.json_ld(html)
            types = [n.get('@type') for n in nodes]
            self.assertIn('CollectionPage', types, c['key'])
            self.assertIn('BreadcrumbList', types, c['key'])
            self.assertNotIn('FAQPage', types, c['key'])
            item_list = next(n for n in nodes if n.get('@type') == 'ItemList')
            main = html.split('<main', 1)[1].split('</main>', 1)[0]
            listed = ''.join(re.findall(r'<ul class="catalogue-author-books">(.*?)</ul>', main, re.S))
            in_html = list(dict.fromkeys(re.findall(r'<a [^>]*href="(/recomendaciones/libros/[^"#]+/)"', listed)))
            in_schema = [i['url'].removeprefix(builder.SITE) for i in item_list['itemListElement']]
            self.assertEqual(in_html, in_schema, c['key'])
            self.assertEqual(item_list['numberOfItems'], len(in_schema))
            self.assertEqual([i['position'] for i in item_list['itemListElement']], list(range(1, len(in_schema) + 1)))
            title = re.search(r'<title>(.*?)</title>', html).group(1)
            self.assertLessEqual(len(title), 75, title)
            self.assertIn('<h1>' + builder.esc(c['title']) + '</h1>', main)
            self.assertIn(builder.miles(len(c['libros'])) + ' libros de la categoría', main)
            self.assertIn('<link rel="canonical" href="' + builder.SITE + c['link'] + '"', html)
        index = builder.render_categories_index(self.data, self.books, self.template)
        for c in self.pages():
            self.assertIn('href="' + c['link'] + '"', index)

    def test_sitemap_and_registry_only_for_pages(self):
        pages = self.pages()
        entries = builder.category_registry_entries(pages)
        self.assertEqual({e['url'] for e in entries}, {c['link'] for c in pages} | {builder.CATEGORIES_BASE})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for c in pages:
                page = root / c['link'].strip('/') / 'index.html'
                page.parent.mkdir(parents=True, exist_ok=True)
                page.write_text(builder.render_category(c, self.data, self.books, self.template), encoding='utf-8')
            stale = root / builder.CATEGORIES_BASE.strip('/') / 'novela' / 'gen-corto' / 'index.html'  # bajó del mínimo
            stale.parent.mkdir(parents=True, exist_ok=True)
            stale.write_text(builder.category_redirect(), encoding='utf-8')
            urls = [u for u in sitemap.collect_urls(root) if '/recomendaciones/categorias/' in u]
        self.assertEqual(sorted(urls), sorted(builder.SITE + c['link'] for c in pages))

    def test_category_paths_are_publishable(self):
        refresh = importlib.util.spec_from_file_location('publish_reading_refresh_categorias', ROOT / 'scripts/publish-reading-refresh.py')
        publisher = importlib.util.module_from_spec(refresh)
        refresh.loader.exec_module(publisher)
        for path in ('recomendaciones/categorias/index.html', 'recomendaciones/categorias/novela/index.html',
                     'recomendaciones/categorias/comic-y-manga/manga/index.html'):
            self.assertTrue(publisher.allowed_path(path), path)
        self.assertFalse(publisher.allowed_path('recomendaciones/categorias/a/b/c/index.html'))

    def test_config_contract(self):
        slug = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
        for key in CFG['excluir'] + list(CFG['equivalentes']) + list(CFG['titulos']):
            self.assertTrue(all(slug.fullmatch(part) for part in key.split('/')) and key.count('/') <= 1, key)
        for target in CFG['equivalentes'].values():
            self.assertTrue(slug.fullmatch(target), target)
        for title in CFG['titulos'].values():
            self.assertLessEqual(len(title + ': novedades y próximos'), 75, title)


if __name__ == '__main__':
    unittest.main()
