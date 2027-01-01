"""Índice compacto del catálogo (recomendaciones/indice-catalogo.json).

El JS filtra sobre este índice en vez de bajar las ~260 páginas HTML (13 MB en móvil, 12/12). Para que el filtro dé lo
mismo que con las tarjetas, cada fila debe llevar exactamente los atributos data-* de su tarjeta estática y estar en la
página que dice su posición. Usa datos y plantilla reales con un trozo del catálogo; sin red.
"""
import collections
import html
import importlib.util
import json
import re
import shutil
import subprocess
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


# Contrato de tamaño (23/12): el índice crece con el catálogo, así que el tope es por libro, no fijo. Con el catálogo
# real (28.156 libros) el formato 2 da 155 B/libro (antes 278); la muestra del test, más pequeña, paga más diccionario.
MAX_BYTES_PER_BOOK = 200
MAX_HEADER_BYTES = 4000

JS_SEARCH = r'''
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const pick = name => { const m = new RegExp('\n  const ' + name + ' = [^\n]*(?:\n(?!  const )[^\n]*)*').exec(src); if (!m) throw new Error(name); return m[0]; };
// searchOf usa catalogueRules (#2824): se carga el bloque entre sus marcas, como qa/lib/reglas-catalogo.mjs.
const rules = /\/\/ <reglas-catalogo>[\s\S]*?\/\/ <\/reglas-catalogo>/.exec(src); if (!rules) throw new Error('reglas-catalogo');
eval(rules[0].replace('const catalogueRules', 'var catalogueRules'));
eval(['decodeIndex', 'normalize', 'searchQuery', 'sourceOf', 'searchOf'].map(pick).join('\n').replace(/const /g, 'var '));
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const data = decodeIndex(input.index);
const cards = data.rows.map(row => { const d = {}; data.cols.forEach((c, i) => { if (row[i] !== '') d[c.replace(/-([a-z])/g, (m, x) => x.toUpperCase())] = String(row[i]); }); return {dataset: d}; });
const find = q => { const terms = searchQuery(q).split(' '); return cards.filter(c => terms.every(t => searchOf(c).includes(t))).map(c => c.dataset.bookId); };
process.stdout.write(JSON.stringify({rows: data.rows, hits: input.queries.map(find)}));
'''


JS_SHARDS = r'''
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const shardsSrc = /\n  const shards = [\s\S]*?\n  };/.exec(src); if (!shardsSrc) throw new Error('shards');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const run = new Function('root', 'routeData', 'fullCards', 'let shardOf = null, restCols = null;' + shardsSrc[0] + '\nreturn shards();');
const cards = input.cards.map(([id, rutas]) => ({dataset: rutas === null ? {bookId: id} : {bookId: id, rutas}}));
const of = run({dataset: {catalogueTarjetas: String(input.size)}}, {routes: input.routes}, cards);
process.stdout.write(JSON.stringify(cards.map(card => [card.dataset.bookId, of.get(card)])));
'''


def card_attrs(page):
    return [{name: html.unescape(value) for name, value in ATTR.findall(tag)} for tag in CARD.findall(page)]


class CatalogueIndexTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        builder.index_categories(data, reparto=True)
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS.update(builder.load_own_texts(ROOT))
        books = builder.validate(data, ROOT)
        cls.data = data
        # Más de dos páginas, con libros de portada provisional y sin ella, sin recorrer los 25.000 del catálogo.
        books = sorted(books, key=lambda b: b['id'])[:builder.CATALOGUE_PAGE_SIZE * 2 + 30]
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.ctx = builder.hub_context(data, books)
        cls.pages = builder.render_hub_pages(data, books, template, cls.ctx)
        cls.files = builder.catalogue_index_files(data, cls.ctx)
        cls.cards = builder.catalogue_card_files(cls.ctx, cls.pages)
        cls.tap = builder.catalogue_first_tap_files(cls.ctx, cls.pages)
        cls.search = builder.catalogue_search_files(data, cls.ctx)
        cls.raw = cls.files[builder.CATALOGUE_INDEX_PATH]
        base, texts = json.loads(cls.raw), json.loads(cls.files[builder.CATALOGUE_TEXTS_PATH])
        cls.base, cls.texts = base, texts
        # El índice entero, como lo tiene el navegador después de buscar.
        cls.packed = dict(base, cols=base['cols'] + texts['cols'], dict={**base['dict'], **texts['dict']},
                          columns={**base['columns'], **texts['columns']})
        cls.index = dict(cls.packed, schema_version=1, rows=builder.decode_catalogue_index(cls.packed))
        cls.data = data

    def test_first_tap_files_match_what_filtering_the_index_gives(self):
        """La primera pulsación se pinta con estos ficheros: total, orden, hijos y tarjetas de filtrar el índice a mano."""
        routes = [[p.split(',') if p else [] for p in r.split('|')] for r in builder.amazon_routes()['routes']]
        chips = re.findall(r'<input type="checkbox" value="([^"]+)" data-show-only data-facet-for="grande"', self.pages[0])
        prefix = f'{builder.CATALOGUE_CARDS_DIR}/inicio-'
        self.assertTrue(chips)
        self.assertEqual({f'{prefix}{c}.json' for c in chips}, set(self.tap) - {f'{prefix}{builder.KINDLE_UNLIMITED}.json'})
        visible = [b for b in self.ctx['books'] if builder.in_default_view(b, self.ctx['anchor'], None)]
        for chip in chips:
            data = json.loads(self.tap[f'{prefix}{chip}.json'])
            level = ['tipo', 'gen'].index(data['nivel'])
            names = [value for value, *_ in builder.amazon_routes()['names'][data['nivel']]]
            grandes = [value for value, *_ in builder.amazon_routes()['names']['grande']]
            at, ids, kids = str(grandes.index(chip)), [], collections.Counter()
            for b in visible:
                own = [routes[i] for i in builder.book_routes(b)]
                own = [r for r in own if at in r[3]]
                if own:
                    ids.append(b['id'])
                    kids.update({names[int(v)] for r in own for v in r[level]})
            self.assertEqual(data['version'], self.ctx['version'])
            self.assertEqual(data['total'], len(ids))
            self.assertEqual(data['hijos'], dict(kids))
            shown = [re.search(r' data-book-id="([^"]*)"', li)[1] for li in data['tarjetas']]
            self.assertEqual(shown, ids[:builder.CATALOGUE_PAGE_SIZE])
            for li in data['tarjetas']:
                self.assertTrue(any(li in page for page in self.pages), li[:200])

    def test_kindle_plus_file_is_the_kindle_view_with_its_box_ticked(self):
        """La casilla Kindle+ de la vista Kindle se pinta con su fichero: los libros con Kindle incluido, en su orden."""
        books = [dict(b) for b in self.ctx['books']]
        kindle = [b for b in books if builder.in_default_view(b, self.ctx['anchor'], None) and 'ebook' in builder.book_formats(b)]
        self.assertGreater(len(kindle), 2)
        today = builder.HOY or builder.site_clock.site_today().isoformat()
        for b in books:
            b.pop('formatos_en_suscripcion', None)
        name = f'{builder.CATALOGUE_CARDS_DIR}/inicio-{builder.KINDLE_UNLIMITED}.json'
        self.assertNotIn(name, builder.catalogue_first_tap_files({**self.ctx, 'books': books}, self.pages))
        for b in kindle[::2]:
            b['formatos_en_suscripcion'] = {'ebook': today}
        data = json.loads(builder.catalogue_first_tap_files({**self.ctx, 'books': books}, self.pages)[name])
        self.assertEqual((data['version'], data['total']), (self.ctx['version'], len(kindle[::2])))
        shown = [re.search(r' data-book-id="([^"]*)"', li)[1] for li in data['tarjetas']]
        self.assertEqual(shown, [b['id'] for b in kindle[::2]][:builder.CATALOGUE_PAGE_SIZE])

    def test_search_files_hold_every_book_under_each_word_of_its_title_and_author(self):
        """La primera búsqueda se pinta con estos ficheros: ningún libro puede faltar en el de una palabra suya."""
        prefix = f'{builder.CATALOGUE_CARDS_DIR}/buscar-'
        files = {name[len(prefix):-5]: json.loads(text) for name, text in self.search.items()}
        self.assertTrue(files)
        cards = {name: json.loads(text) for name, text in self.cards.items()}
        for start, data in files.items():
            self.assertRegex(start, '^[a-z0-9]{3}$')
            self.assertEqual(data['version'], self.ctx['version'])
            self.assertEqual(data['comunes'], sorted(w for w in builder.CATALOGUE_SEARCH_COMMON if w.startswith(start)))
            for book_id, _title, _author, seal, number in data['libros']:
                self.assertLess(seal, len(data['sellos']))
                self.assertIn(book_id, json.dumps(cards[f'{builder.CATALOGUE_CARDS_DIR}/{number}.json']))
        at = {c: i for i, c in enumerate(builder.CATALOGUE_INDEX_COLS)}
        for b, cells in zip(self.ctx['books'], builder.catalogue_index_rows(self.data, self.ctx), strict=True):
            for word in builder._search_words(cells[at['title']]) + builder._search_words(cells[at['author']]):
                if re.fullmatch('[a-z0-9]{3}', word[:3]) and word not in builder.CATALOGUE_SEARCH_COMMON:
                    self.assertIn(b['id'], [row[0] for row in files[word[:3]]['libros']], f"{b['id']}: falta en «{word}»")

    def test_header_matches_the_pages(self):
        index, size = self.index, builder.CATALOGUE_PAGE_SIZE
        self.assertEqual(self.packed['schema_version'], 2)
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

    def test_filtering_does_not_download_the_search_texts(self):
        """24/12: el primer filtro bajaba 1,2 MB (10 s con móvil lento) y tres cuartos eran títulos, autores y editoriales."""
        self.assertEqual(self.texts['cols'], ['title', 'author', 'publisher'])
        self.assertFalse(set(self.texts['cols']) & set(self.base['cols']))
        self.assertEqual((self.texts['version'], self.texts['total']), (self.base['version'], self.base['total']))
        self.assertEqual(set(self.base['cols']) | set(self.texts['cols']), set(builder.CATALOGUE_INDEX_COLS))
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        self.assertIn("/recomendaciones/indice-textos.json", js)

    def test_view_and_rest_split_the_filter_index_without_losing_anything(self):
        """26/12: al tocar una pestaña se bajaba el índice entero (532 KB con zstd, ~3 s con 4G lento) solo para saber qué
        libros van en ella. La vista lleva identidad, fechas, portada provisional y formatos; el resto, lo demás, en el
        mismo orden de filas. El índice entero se sigue escribiendo para el JS viejo (caché o service worker)."""
        base = self.base
        view = json.loads(self.files[builder.CATALOGUE_VIEW_PATH])
        rest = json.loads(self.files[builder.CATALOGUE_REST_PATH])
        self.assertEqual(builder.CATALOGUE_VIEW_PATH, 'recomendaciones/indice-catalogo-vista.json')
        self.assertEqual(builder.CATALOGUE_REST_PATH, 'recomendaciones/indice-catalogo-resto.json')
        self.assertEqual(view['cols'], ['book-id', 'isbn', 'formats', 'published', 'no-cover', 'published-month', 'year'])
        self.assertEqual(view['rest'], rest['cols'], 'la vista dice qué columnas faltan y el resto trae exactamente esas')
        self.assertFalse(set(view['cols']) & set(rest['cols']))
        self.assertEqual(set(view['cols']) | set(rest['cols']), set(base['cols']), 'vista y resto son el índice de filtrar entero')
        for part in (view, rest):
            self.assertEqual((part['schema_version'], part['version'], part['total'], part['page_size']),
                             (2, base['version'], base['total'], base['page_size']))
        # Fila a fila, vista + resto dan lo mismo que el índice entero (que sigue escribiéndose igual).
        full = [dict(zip(base['cols'], row)) for row in builder.decode_catalogue_index(base)]
        joined = [{**dict(zip(view['cols'], a)), **dict(zip(rest['cols'], b))}
                  for a, b in zip(builder.decode_catalogue_index(view), builder.decode_catalogue_index(rest))]
        self.assertEqual(joined, full)
        # La vista es la parte pequeña: con el catálogo real, 158 KB de 532 (zstd).
        self.assertLess(len(self.files[builder.CATALOGUE_VIEW_PATH]), 0.6 * len(self.raw))

    def test_script_paints_from_the_view_and_falls_back_to_the_whole_index(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        self.assertIn("VIEW_PATH = '/recomendaciones/indice-catalogo-vista.json'", js)
        self.assertIn("REST_PATH = '/recomendaciones/indice-catalogo-resto.json'", js)
        self.assertIn('await readIndex(beforeParse, VIEW_PATH)', js)
        self.assertRegex(js, r'readIndex\(beforeParse, VIEW_PATH\)[^\n]*\n\s*if \(!(\w+)\) \{ try \{ \1 = await readIndex\(beforeParse\);',
                         'sin vista (despliegue viejo, caché) se lee el índice entero')
        self.assertRegex(js, r'(fetch|read)Index\([^()]*REST_PATH\)', 'el resto se pide por su ruta')
        self.assertIn('if (restCols && needsRest(v))', js, 'un filtro que necesita el resto lo espera')

    def test_size_scales_with_the_number_of_books(self):
        raw = self.raw.encode('utf-8')
        total = self.packed['total']
        self.assertGreater(total, 0)
        self.assertLessEqual(len(raw), MAX_HEADER_BYTES + MAX_BYTES_PER_BOOK * total,
                             f'{len(raw)} B para {total} libros ({len(raw) / total:.0f} B/libro, tope {MAX_BYTES_PER_BOOK})')
        v1 = json.dumps({k: v for k, v in self.index.items() if k not in ('dict', 'columns')}, ensure_ascii=False, separators=(',', ':'))
        self.assertLess(len(raw), len(v1.encode('utf-8')), 'el formato 2 debe pesar menos que el de filas')

    def test_format_2_roundtrips_to_the_same_rows(self):
        rows = [[f'isbn-97800000000{i % 10}', 'novela', 'adultos', f'Título {i}', 'Ana, Luis', '', f'97800000000{i % 10}', 'ebook', '', '', '', '', str(100 + i), '', '', '', ''] for i in range(30)]
        rows[3][0] = 'propio-libro'
        rows[4][6] = ''
        rows[4][0] = 'isbn-'
        # Una columna nueva del índice (la de sagas, #3141) no deja la muestra corta: el resto va vacío.
        rows = [r + [''] * (len(builder.CATALOGUE_INDEX_COLS) - len(r)) for r in rows]
        packed = json.loads(json.dumps(builder.encode_catalogue_index(rows, 'abc')))
        self.assertEqual(builder.decode_catalogue_index(packed), rows)
        self.assertIn('group', packed['dict'])
        self.assertNotIn('title', packed['dict'])

    @unittest.skipUnless(shutil.which('node'), 'node no está instalado')
    def test_js_decodes_like_python_and_synthetic_search_finds_title_author_and_isbn(self):
        rows = self.index['rows']
        cols = self.index['cols']
        col = {c: i for i, c in enumerate(cols)}
        sample = [r for r in rows if r[col['isbn']] and r[col['author']]][:5]
        self.assertTrue(sample)
        queries, expected = [], []
        for r in sample:
            for q in (r[col['title']], r[col['author']].split(',')[0], 'ISBN ' + r[col['isbn']]):
                queries.append(q)
                expected.append(r[col['book-id']])
        out = subprocess.run(['node', '-e', JS_SEARCH, str(ROOT / 'assets/reading-catalogue.js')], input=json.dumps({'index': self.packed, 'queries': queries}),
                             capture_output=True, text=True, encoding='utf-8', check=False, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        result = json.loads(out.stdout)
        self.assertEqual(result['rows'], rows, 'el JS decodifica el formato 2 igual que Python')
        for q, book, hits in zip(queries, expected, result['hits']):
            self.assertIn(book, hits, f'la búsqueda «{q}» no encuentra {book}')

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

    def test_card_files_hold_every_card_once_with_the_html_of_its_page(self):
        found = {}
        for path, text in self.cards.items():
            self.assertRegex(path, r'^recomendaciones/tarjetas/[0-9]+[.]json$')
            data = json.loads(text)
            self.assertEqual(data['version'], self.ctx['version'])
            self.assertTrue(0 < len(data['tarjetas']) <= builder.CATALOGUE_CARDS_SIZE)
            self.assertFalse(set(found) & set(data['tarjetas']))
            found.update(data['tarjetas'])
        self.assertEqual(set(found), {b['id'] for b in self.ctx['books']})
        pages = ''.join(self.pages)
        for book, inner in found.items():
            self.assertIn('>' + inner + '</li>', pages, book)
            self.assertNotIn('data-catalogue-book', inner, book)
            self.assertEqual(inner.count('<li'), inner.count('</li>'), book)

    def test_script_finds_each_card_in_the_file_the_builder_wrote(self):
        # El reparto no se publica: lo calculan las dos partes. Si una cambia sola, el JS pediría ficheros equivocados.
        node = shutil.which('node')
        if not node:
            self.skipTest('sin node')
        cards = [[a['data-book-id'], a.get('data-rutas')] for page in self.pages for a in card_attrs(page)]
        payload = json.dumps({'cards': cards, 'size': builder.CATALOGUE_CARDS_SIZE, 'routes': (builder.amazon_routes() or {}).get('routes') or []})
        out = subprocess.run([node, '-e', JS_SHARDS, str(ROOT / 'assets/reading-catalogue.js')], input=payload, capture_output=True, text=True,
                             encoding='utf-8', check=False, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        expected = {book: int(Path(path).stem) for path, text in self.cards.items() for book in json.loads(text)['tarjetas']}
        self.assertEqual(dict(json.loads(out.stdout)), expected)

    def test_card_files_are_generated_and_not_versioned(self):
        folder = builder.CATALOGUE_CARDS_DIR + '/'
        self.assertIn('/' + folder, (ROOT / '.gitignore').read_text(encoding='utf-8'))
        for script in ('scripts/materializar_generados.py', 'scripts/publish-reading-refresh.py', 'scripts/ci_content_lane.py'):
            self.assertIn(folder, (ROOT / script).read_text(encoding='utf-8'), script)
        self.assertIn(f'data-catalogue-tarjetas="{builder.CATALOGUE_CARDS_SIZE}"', self.pages[0])

    def test_index_is_a_generated_output_of_the_builder_and_is_not_versioned(self):
        self.assertEqual(builder.CATALOGUE_INDEX_PATH, 'recomendaciones/indice-catalogo.json')
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('/' + builder.CATALOGUE_INDEX_PATH, ignore)
        materializar = (ROOT / 'scripts/materializar_generados.py').read_text(encoding='utf-8')
        self.assertIn(builder.CATALOGUE_INDEX_PATH, materializar)
        self.assertIn('/' + builder.CATALOGUE_TEXTS_PATH, ignore)
        self.assertIn(builder.CATALOGUE_TEXTS_PATH, materializar)
        publicar = (ROOT / 'scripts/publish-reading-refresh.py').read_text(encoding='utf-8')
        carril = (ROOT / 'scripts/ci_content_lane.py').read_text(encoding='utf-8')
        for path in (builder.CATALOGUE_VIEW_PATH, builder.CATALOGUE_REST_PATH):
            self.assertIn('/' + path, ignore)
            for script in (materializar, publicar, carril):
                self.assertIn(path, script)


if __name__ == '__main__':
    unittest.main()
