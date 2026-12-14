"""Índice compacto del catálogo (recomendaciones/indice-catalogo.json).

El JS filtra sobre este índice en vez de bajar las ~260 páginas HTML (13 MB en móvil, 12/12). Para que el filtro dé lo
mismo que con las tarjetas, cada fila debe llevar exactamente los atributos data-* de su tarjeta estática y estar en la
página que dice su posición. Usa datos y plantilla reales con un trozo del catálogo; sin red.
"""
import html
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

spec = importlib.util.spec_from_file_location('build_reading_catalogue_index', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

CARD = re.compile(r'<li class="catalogue-card" (data-catalogue-book[^>]*)>')
ATTR = re.compile(r'([a-z][a-z0-9-]*)(?:="([^"]*)")?')


def card_attrs(page):
    return [{name: html.unescape(value) for name, value in ATTR.findall(tag)} for tag in CARD.findall(page)]


class CatalogueIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        builder.index_categories(data)
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS.update(builder.load_own_texts(ROOT))
        books = builder.validate(data, ROOT)
        # Más de dos páginas, con libros de portada provisional y sin ella, sin recorrer los 25.000 del catálogo.
        books = sorted(books, key=lambda b: b['id'])[:builder.CATALOGUE_PAGE_SIZE * 2 + 30]
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.ctx = builder.hub_context(data, books)
        cls.pages = builder.render_hub_pages(data, books, template, cls.ctx)
        cls.index = json.loads(builder.catalogue_index(data, cls.ctx))

    def test_header_matches_the_pages(self):
        index, size = self.index, builder.CATALOGUE_PAGE_SIZE
        self.assertEqual(index['schema_version'], 1)
        self.assertEqual(index['version'], self.ctx['version'])
        self.assertEqual(index['page_size'], size)
        self.assertEqual(index['total'], len(index['rows']))
        self.assertEqual(index['total'], len(self.ctx['books']))
        self.assertEqual(len(self.pages), 3)
        self.assertIn(f'data-catalogue-version="{index["version"]}"', self.pages[0])
        self.assertIn(f'data-catalogue-index="/{builder.CATALOGUE_INDEX_PATH}?v={index["version"]}"', self.pages[0])

    def test_every_row_has_the_attributes_of_its_static_card_at_the_same_position(self):
        index, size = self.index, builder.CATALOGUE_PAGE_SIZE
        cols = index['cols']
        self.assertEqual(cols[0], 'book-id')
        position = 0
        for number, page in enumerate(self.pages, start=1):
            for card in card_attrs(page):
                row = dict(zip(cols, index['rows'][position]))
                self.assertEqual(position // size + 1, number, 'la fila i está en la página i // page_size + 1')
                self.assertEqual(row['book-id'], card['data-book-id'])
                for col in cols:
                    name = 'data-' + col
                    if row[col] == '':
                        self.assertNotIn(name, card, f'{card["data-book-id"]}: {name} vacío en el índice y presente en la tarjeta')
                    elif col == 'no-cover':
                        self.assertIn(name, card)
                    else:
                        self.assertEqual(row[col], card[name], f'{card["data-book-id"]}: {name}')
                known = {'data-' + c for c in cols} | {'data-catalogue-book', 'data-card'}
                self.assertEqual(set(card) - known, set(), 'la tarjeta lleva un atributo que el índice no tiene')
                position += 1
        self.assertEqual(position, index['total'])

    def test_no_cover_flag_and_optional_columns_are_present(self):
        rows = [dict(zip(self.index['cols'], row)) for row in self.index['rows']]
        self.assertTrue(any(r['no-cover'] == '1' for r in rows) or not any(builder.portada_provisional.es_provisional(b) for b in self.ctx['books']))
        for needed in ('book-id', 'title', 'author', 'isbn', 'categories', 'group', 'formats', 'published', 'pages', 'format-prices'):
            self.assertIn(needed, self.index['cols'])

    def test_script_filters_on_the_index_and_only_fetches_pages_of_painted_cards(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        # El índice sustituye a la descarga de todas las páginas; sin índice o si falla, sigue la ruta de páginas.
        self.assertIn('root.dataset.catalogueIndex', js)
        self.assertIn("/recomendaciones/indice-catalogo.json", js)
        self.assertIn('Promise.all(continuation.map(link => readPage(link)))', js, 'la ruta sin índice se conserva')
        # El HTML de la tarjeta se pide a su página al pintarla (una vez por página), no al arrancar.
        self.assertIn('pageHtml(lazy.page)', js)
        self.assertIn('pageCache', js)
        self.assertEqual(js.count('readPage('), 3, 'definición, ruta sin índice y página bajo demanda')

    def test_index_is_a_generated_output_of_the_builder_and_is_not_versioned(self):
        self.assertEqual(builder.CATALOGUE_INDEX_PATH, 'recomendaciones/indice-catalogo.json')
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('/' + builder.CATALOGUE_INDEX_PATH, ignore)
        materializar = (ROOT / 'scripts/materializar_generados.py').read_text(encoding='utf-8')
        self.assertIn(builder.CATALOGUE_INDEX_PATH, materializar)


if __name__ == '__main__':
    unittest.main()
