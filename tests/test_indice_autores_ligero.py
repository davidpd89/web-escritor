"""Índice ligero de autores y sellos (26/12/2026, QA de visitante en #3220).

Buscar en /recomendaciones/autores/ bajaba las 80 páginas del índice (1,9 MB comprimidos, 13 MB de HTML, 4,6 s en PC); el de
editoriales, 39. Ahora `hub_index_files` escribe los data-* de cada tarjeta (indice-<clave>.json), lo que su búsqueda añade
al nombre (indice-<clave>-textos.json) y su HTML en ficheros de HUB_CARDS_SIZE (tarjetas/<clave>-N.json), y el JS los usa en
vez de las páginas. Clase de fallo: que el JSON deje de decir lo mismo que las páginas (un autor de más o de menos, un
atributo distinto, otro HTML) o que el JS pida un fichero que el build no escribe. Sin red y sin construir el catálogo.
"""
import html
import importlib.util
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('brc_indice_ligero', ROOT / 'scripts' / 'build-reading-catalogue.py')
BRC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRC)
JS = ROOT / 'assets' / 'reading-catalogue.js'
CARD = re.compile(r'<li class="catalogue-card" data-catalogue-book([^>]*)>(.*?)</li>(?=<li class="catalogue-card"|</ul>)', re.S)

JS_DECODE = r'''
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const pick = name => { const m = new RegExp('\n  const ' + name + ' = [^\n]*(?:\n(?!  const )[^\n]*)*').exec(src); if (!m) throw new Error(name); return m[0]; };
eval(pick('decodeIndex').replace(/const /g, 'var '));
const shardsSrc = /\n  const shards = [\s\S]*?\n  };/.exec(src); if (!shardsSrc) throw new Error('shards');
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const data = decodeIndex(input.index);
const fullCards = data.rows.map((row, i) => ({row: i, dataset: {bookId: row[data.cols.indexOf('book-id')]}}));
const run = new Function('root', 'routeData', 'fullCards', 'let shardOf = null, restCols = null;' + shardsSrc[0] + '\nreturn shards();');
const of = run({dataset: {catalogueTarjetas: String(input.size), catalogueHub: input.hub}}, null, fullCards);
process.stdout.write(JSON.stringify({rows: data.rows, shards: fullCards.map(card => [card.dataset.bookId, of.get(card)])}));
'''


def attrs_of(tag):
    return {k: html.unescape(v) for k, v in re.findall(r' ([a-z][a-z0-9-]*)(?:="([^"]*)")?', tag)}


def publisher_row(i):
    libro = {'id': f'b{i}', 'titulo': f'Libro «{i}» & más', 'edicion': 'Rústica', 'isbn13': f'97800000{i:05d}', 'portada_local': f'/assets/reading-covers/isbn-97800000{i:05d}.webp',
             'portada_ancho': 360, 'portada_alto': 545, 'autores': ['Ana'], 'fecha_publicacion': '2020-01-01', 'fecha_actualizacion': '2020-01-01'}
    return {'p': {'slug': f'sello-{i}', 'nombre': f'Sello Ñandú {i}', 'grupo': 'Sello'}, 'name': f'Sello Ñandú {i}', 'org_name': f'Sello Ñandú {i}', 'books': [libro],
            'groups': ['novela'], 'categories': ['novela', 'editorial-sellos-independientes'], 'pairs': [('grupo', 'novela')], 'genres': [], 'dates': ['2020-01-01'] if i % 3 else ['2031-05-01'],
            'latest': '2020-01-01' if i % 3 else '', 'upcoming': [] if i % 3 else ['2031-05-01'], 'latest_label': '2020', 'upcoming_label': '' if i % 3 else '1 de mayo de 2031',
            'score': i % 7, 'owner': 'Sellos independientes', 'owners': ['Sellos independientes'], 'authors': 1}


class IndiceLigeroTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = BRC.publisher_hub_spec()
        cls.rows = [publisher_row(i) for i in range(BRC.CATALOGUE_PAGE_SIZE + 17)]  # dos páginas, la segunda a medias
        books = [b for r in cls.rows for b in r['books']]
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.pages = [BRC.render_hub_index(cls.spec, cls.rows, books, template, {'categorias': []}, n) for n in (1, 2)]
        cls.files = BRC.hub_index_files(cls.spec, cls.rows)
        cls.cards = [m for page in cls.pages for m in CARD.findall(page)]

    def test_una_fila_por_tarjeta_con_sus_atributos_en_el_mismo_orden(self):
        index = json.loads(self.files[BRC.hub_index_path(self.spec)])
        texts = json.loads(self.files[BRC.hub_index_path(self.spec, '-textos')])
        rows, words = BRC.decode_catalogue_index(index), BRC.decode_catalogue_index(texts)
        self.assertEqual(len(self.cards), len(self.rows))
        self.assertEqual((index['total'], texts['total'], index['page_size']), (len(self.rows), len(self.rows), BRC.CATALOGUE_PAGE_SIZE))
        version = re.search(r'data-catalogue-version="([^"]+)"', self.pages[0])[1]
        self.assertEqual((index['version'], texts['version']), (version, version))
        self.assertNotIn('search', index['cols'])
        for (tag, _inner), row, (text,) in zip(self.cards, rows, words):
            attrs = attrs_of(tag)
            search = attrs.pop('data-search')
            self.assertEqual(attrs.pop('data-card'), 'libro', 'la misma marca que pone el JS a todas (assets/reading-catalogue.js)')
            self.assertEqual({k: v for k, v in zip(index['cols'], row) if v != ''}, {k[5:]: v for k, v in attrs.items()})
            self.assertEqual(attrs['data-title'] + ' ' + text, search, 'el JS rehace data-search con el nombre y el texto')

    def test_cada_tarjeta_esta_en_su_fichero_con_el_html_de_su_pagina(self):
        found = {}
        for path, text in self.files.items():
            if '/tarjetas/' not in path:
                continue
            self.assertRegex(path, r'^recomendaciones/tarjetas/editoriales-[0-9]+[.]json$')
            data = json.loads(text)
            for book, inner in data['tarjetas'].items():
                found[book] = (int(Path(path).stem.split('-')[1]), inner)
        for i, (tag, inner) in enumerate(self.cards):
            self.assertEqual(found[attrs_of(tag)['data-book-id']], (i // BRC.HUB_CARDS_SIZE, inner))
        self.assertEqual(len(found), len(self.cards))

    @unittest.skipUnless(shutil.which('node'), 'node no está instalado')
    def test_el_js_decodifica_igual_y_pide_el_fichero_que_escribe_el_build(self):
        index = json.loads(self.files[BRC.hub_index_path(self.spec)])
        out = subprocess.run(['node', '-e', JS_DECODE, str(JS)], input=json.dumps({'index': index, 'size': BRC.HUB_CARDS_SIZE, 'hub': self.spec['key']}),
                             capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
        result = json.loads(out.stdout)
        self.assertEqual(result['rows'], BRC.decode_catalogue_index(index))
        self.assertEqual({b: n for b, n in result['shards']}, {attrs_of(tag)['data-book-id']: i // BRC.HUB_CARDS_SIZE for i, (tag, _) in enumerate(self.cards)})

    def test_la_primera_pagina_dice_el_tamano_de_los_ficheros_y_sin_js_no_cambia(self):
        self.assertIn(f'data-catalogue-tarjetas="{BRC.HUB_CARDS_SIZE}"', self.pages[0])
        self.assertNotIn('data-catalogue-tarjetas', self.pages[1])
        self.assertNotIn('data-catalogue-index', self.pages[0], 'el índice de libros (indice-catalogo*.json) no es este')

    def test_el_js_usa_el_json_y_si_falla_lee_las_paginas(self):
        js = JS.read_text(encoding='utf-8')
        self.assertIn('/recomendaciones/indice-${HUB}${part}.json', js)
        self.assertIn("hubFetch('-textos')", js)
        self.assertIn("'/recomendaciones/tarjetas/' + (HUB ? HUB + '-' : '')", js)
        self.assertIn('if (!data && !parts) {', js, 'sin JSON (o con uno que no casa) se leen las páginas como antes')
        self.assertIn('Promise.all(continuation.map(link => readPage(link)))', js)

    def test_los_ficheros_son_generados_no_versionados_y_se_publican(self):
        spec = importlib.util.spec_from_file_location('pub_refresh_ligero', ROOT / 'scripts' / 'publish-reading-refresh.py')
        pub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pub)
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        scripts = [(ROOT / s).read_text(encoding='utf-8') for s in ('scripts/materializar_generados.py', 'scripts/ci_content_lane.py', 'scripts/publish-reading-refresh.py')]
        for hub in (BRC.author_hub_spec(), BRC.publisher_hub_spec()):
            for path in (BRC.hub_index_path(hub), BRC.hub_index_path(hub, '-textos')):
                self.assertIn('/' + path + '\n', ignore)
                self.assertTrue(pub.allowed_path(path), path)
                for text in scripts:
                    self.assertIn(path, text)
            self.assertTrue(pub.allowed_path(f"{BRC.CATALOGUE_CARDS_DIR}/{hub['key']}-3.json"))
        self.assertIn('/' + BRC.CATALOGUE_CARDS_DIR + '/', ignore)


if __name__ == '__main__':
    unittest.main()
