"""GEO de las fichas: el JSON-LD describe el libro y el llms.txt lleva la orientación propia.

Usa datos reales; sin peticiones HTTP.
"""
import importlib.util
import json
import re
import unittest
import unittest.mock
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reading_catalogue_geo", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class CatalogueGEO(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / "data/reading-catalogue.json")
        cls.template = (ROOT / "scripts/templates/reading-catalogue.html.tmpl").read_text(encoding="utf-8")
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS.update(builder.load_own_texts(ROOT))
        cls.books = builder.validate(cls.data, ROOT)
        # Como main(): tras validate se activa el índice. Sin él cada ficha recalculaba los derivados de todo el
        # catálogo y la clase pasaba de 900 s con 24.000 libros (carga 51472105310).
        builder.index_categories(cls.data, reparto=False)

    def graph(self, b):
        html = builder.render_book(self.data, b, self.template)
        block = next(x for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S) if '"Book"' in x)
        return {n['@type'] if isinstance(n['@type'], str) else n['@type'][0]: n for n in json.loads(block)['@graph']}, html

    def test_book_schema_is_described_by_its_synopsis_and_the_page_by_its_meta(self):
        for b in self.books[:40]:
            nodes, html = self.graph(b)
            meta = re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
            self.assertEqual(nodes['Book']['description'], builder.schema_synopsis(b), b['id'])
            self.assertNotIn('Antes de elegirlo', nodes['Book']['description'], b['id'])
            self.assertLessEqual(len(nodes['Book']['description']), 501)
            self.assertEqual(builder.html.unescape(meta), nodes['WebPage']['description'], b['id'])

    def test_llms_index_carries_the_validated_audience_text(self):
        authors, publishers = [], []
        text = builder.render_llms_index(self.data, self.books, authors, publishers)
        with_audience = [b for b in self.books if builder.own_summary(b)]
        # Todo libro con «Para quién es» validado lo lleva; los recién incorporados esperan a su texto.
        self.assertEqual(len(with_audience), sum(1 for b in self.books if any(x['modulo'] == 'para_quien' for x in (builder.OWN_TEXTS.get(b['id']) or {}).get('bloques', []))))
        self.assertGreater(len(with_audience), 100)
        lines = {}
        for l in text.splitlines():  # una pasada: buscar la línea de cada libro en todo el texto era cuadrático
            for url in re.findall(r'\]\((\S+?)\)', l):
                lines.setdefault(url.removeprefix(builder.SITE), l)
        for b in with_audience:
            line = lines[builder.url(b)]
            who = builder.own_summary(b).translate(builder.SIN_ANGULOS)  # «>» de una ruta de categorías sale como «›»
            # Entero, salvo cuando la línea llega al tope de 700: entonces cede espacio, pero empieza igual. El margen es
            # de 100: el texto y la sinopsis se cortan los dos en palabra entera (26/12, isbn-9786319195828 quedó en 632).
            self.assertIn('Para quién es: ' + (who if len(line) < 600 else who[:40]), line, b['id'])
            self.assertLessEqual(len(line), 700, b['id'])
            # Misma etiqueta que el generador: sin sinopsis breve de la editorial, el texto es una «Descripción».
            # La publicación de textos del 07/11 se paró aquí con el primer texto propio de un libro sin sinopsis.
            label = 'Sinopsis de la editorial:' if b.get('sinopsis_breve') else 'Descripción:'
            self.assertLess(line.index('Para quién es:'), line.index(label), b['id'])
        self.assertNotIn('sinopsis propia', text)

    def test_own_meta_descriptions_fit_without_cutting_a_sentence(self):
        metas = {b['id']: builder.own_meta_description(b) for b in self.books if builder.OWN_TEXTS.get(b['id'])}
        self.assertGreater(len(metas), 100)
        long = {i: m for i, m in metas.items() if len(m) > 160 or not m.endswith('.')}
        self.assertLessEqual(len(long), 2, long)

    def test_own_meta_is_unique_across_editions_of_the_same_book(self):
        # 02/12/2026: la PR de textos quedó roja con 10 grupos de ediciones (especial, volúmenes, reimpresión) cuya
        # meta propia era idéntica. Choque sintético: mismo título (volúmenes/reimpresiones con otro ISBN), autor y datos.
        base = {'autores': ['Autora Prueba'], 'formato_edicion': 'tapa-blanda', 'numero_paginas': 240, 'estado': 'publicado'}
        a = dict(base, id='prueba-a', isbn13='9780000000001', titulo='Libro de prueba: actas del congreso')
        b = dict(base, id='prueba-b', isbn13='9780000000002', titulo='Libro de prueba: actas del congreso')
        c = dict(base, id='prueba-c', isbn13='9780000000003', titulo='Otro libro distinto')
        bloques = {'bloques': [{'modulo': 'para_quien', 'texto': 'x'}]}
        saved = dict(builder.OWN_TEXTS)
        try:
            builder.OWN_TEXTS.update({x['id']: dict(bloques, id=x['id']) for x in (a, b, c)})
            data = {'libros': [a, b, c]}
            self.assertEqual(builder.own_meta_description(a), builder.own_meta_description(b))
            metas = [builder.own_meta_description(x, data) for x in (a, b, c)]
            self.assertEqual(len(set(metas)), 3, metas)
            self.assertIn('ISBN 9780000000001', metas[0])
            self.assertNotIn('ISBN', metas[2])  # sin choque, la meta no cambia
            self.assertTrue(all(len(m) <= 160 and m.endswith('.') for m in metas), metas)
        finally:
            builder.OWN_TEXTS.clear()
            builder.OWN_TEXTS.update(saved)


class MetaParaQuien(unittest.TestCase):
    """La descripción sale de «Para quién es» solo en los textos del encargo nuevo."""
    TEXTO = 'Interesa a estudiosos del último Lorca: el volumen reúne el drama inacabado de 1936. J. A. Prueba lo anota acto por acto y lo compara con el manuscrito conservado.'

    def meta(self, texto, titulo='Drama sin título', data=None, **t):
        b = {'id': 'p', 'isbn13': '9780000000001', 'titulo': titulo, 'autores': ['Autora Prueba'], 'formato_edicion': 'tapa-blanda', 'numero_paginas': 240}
        with unittest.mock.patch.dict(builder.OWN_TEXTS, {'p': {'id': 'p', 'bloques': [{'modulo': 'para_quien', 'texto': texto}], **t}}):
            return builder._own_meta(b, **(data or {}))

    def test_usa_la_primera_frase_entera(self):
        self.assertEqual(self.meta(self.TEXTO, encargo=2),
                         'Drama sin título, de Autora Prueba. Interesa a estudiosos del último Lorca: el volumen reúne el drama inacabado de 1936.')

    def test_con_titulo_largo_queda_la_frase(self):
        self.assertTrue(self.meta(self.TEXTO, titulo='Actas ' * 25, encargo=2).startswith('Interesa a estudiosos'))

    def test_lleva_el_isbn_si_choca_con_otra_edicion(self):
        self.assertTrue(self.meta(self.TEXTO, encargo=2, data={'ident': 'ISBN 9780000000001'}).endswith('ISBN 9780000000001.'))

    def test_lo_antiguo_y_lo_que_no_cabe_siguen_como_estaban(self):
        for texto, t in ((self.TEXTO, {}), ('Palabra ' * 30 + 'final.', {'encargo': 2}), ('Corta. Otra frase.', {'encargo': 2})):
            self.assertIn('Antes de elegirlo: para quién es.', self.meta(texto, **t))


class BookMetaUnique(unittest.TestCase):
    """Sin datos reales: solo fichas sintéticas."""

    def test_book_meta_is_unique_when_synopses_differ_only_past_the_visible_cut(self):
        # 07/12/2026 (#1926): dos tomos de una saga compartían la contracubierta hasta el corte en palabra y diferían
        # justo antes del carácter 157; la meta visible salió igual y la PR de datos entera quedó roja.
        comun = 'Únete a los mensajeros y reparte paquetes mágicos por todo el mundo. Si recibir un paquete ya ' \
                'emociona, imagina entregarlo al otro lado del mundo'
        self.assertLess(len(comun), 157)
        a = {'id': 'saga-1', 'titulo': 'Saga 1: el primero', 'estado': 'publicado',
             'sinopsis_completa': comun + ' maravillada y lejana.'}
        b = {'id': 'saga-2', 'titulo': 'Saga 2: el segundo', 'estado': 'publicado',
             'sinopsis_completa': comun + ' maravillosa y peligrosa.'}
        c = {'id': 'otro', 'titulo': 'Otro', 'estado': 'publicado', 'sinopsis_completa': 'Un libro distinto.'}
        data = {'libros': [a, b, c]}
        self.assertNotEqual(builder.meta_synopsis(a)[:157], builder.meta_synopsis(b)[:157])
        self.assertEqual(builder.visible_meta(builder.meta_synopsis(a)), builder.visible_meta(builder.meta_synopsis(b)))
        metas = [builder.visible_meta(builder.book_meta_description(data, x)) for x in (a, b, c)]
        self.assertEqual(len(set(metas)), 3, metas)
        self.assertTrue(metas[0].startswith('Saga 1'), metas)
        self.assertEqual(metas[2], 'Un libro distinto.')


class EditionMetaWithoutSynopsis(unittest.TestCase):
    """11/12/2026: el 79 % de las fichas (18 278 de 23 137) no tiene sinopsis y su meta era la descripción base de la
    carga («Edición de X en castellano… Consta de N páginas. La editorial la incluye en…»), cortada con «…». Ahora lleva
    título, autoría, formato, páginas, editorial e ISBN, entera y única."""

    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / "data/reading-catalogue.json")
        builder.index_categories(cls.data, reparto=False)
        cls.books = [b for b in cls.data['libros'] if b['estado'] == 'publicado'
                     and not builder.has_real_synopsis(b) and b.get('autores') and b.get('isbn13')]

    def test_every_book_without_synopsis_gets_a_whole_unique_meta_with_isbn(self):
        self.assertGreater(len(self.books), 1000)
        metas = {b['id']: builder.book_meta_description(self.data, b) for b in self.books}
        largas = {i: m for i, m in metas.items() if len(m) > 160 or not m.endswith('.')}
        self.assertEqual(largas, {})
        sin_isbn = [i for i, m in metas.items() if 'ISBN ' not in m]
        self.assertEqual(sin_isbn, [])
        self.assertEqual(len(set(metas.values())), len(metas))
        self.assertFalse([i for i, m in metas.items() if 'La editorial la incluye' in m or 'Consta de' in m])

    def test_synthetic_book_keeps_facts_and_drops_publisher_first(self):
        b = {'id': 'x', 'titulo': 'Un libro', 'autores': ['Ana Gil'], 'formato_edicion': 'tapa-blanda',
             'numero_paginas': 240, 'editorial': 'Editorial X', 'isbn13': '9780000000001', 'estado': 'publicado'}
        self.assertEqual(builder.book_meta_description({'libros': [b]}, b),
                         'Un libro, de Ana Gil: tapa blanda, 240 páginas, Editorial X, ISBN 9780000000001.')
        largo = dict(b, editorial='E' * 150)
        self.assertEqual(builder.book_meta_description({'libros': [largo]}, largo),
                         'Un libro, de Ana Gil: tapa blanda, 240 páginas, ISBN 9780000000001.')

    def test_books_with_synopsis_keep_the_synopsis_as_meta(self):
        b = {'id': 'y', 'titulo': 'Otro', 'autores': ['Ana Gil'], 'isbn13': '9780000000002', 'estado': 'publicado',
             'sinopsis_completa': 'Una historia distinta.'}
        self.assertEqual(builder.book_meta_description({'libros': [b]}, b), 'Una historia distinta.')


if __name__ == "__main__":
    unittest.main()
