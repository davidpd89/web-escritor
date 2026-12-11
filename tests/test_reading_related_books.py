"""«También te puede interesar»: mismo público y lo más parecido primero, no lo primero del alfabeto con una etiqueta común."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

from contrato_libros import incumplen
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_related', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class RelatedBooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = [b for b in cls.data['libros'] if b['estado'] == 'publicado']
        cls.by_url = {builder.url(b): b for b in cls.books}
        builder.index_categories(cls.data)  # sin índice, cada ficha recorre todas las relaciones: minutos
        # Dos recorridos del catálogo entero pedían el mismo ranking por libro (2N); los datos no cambian entre
        # tests, así que se calcula una vez (CI-019 de la auditoría de Actions, 177 s el fichero en #1881).
        cls._related_cache = {}

    def related(self, b):
        cache = type(self)._related_cache
        if b['id'] not in cache:
            html = builder.related_books(self.data, b)
            cache[b['id']] = tuple(self.by_url[u] for u in dict.fromkeys(re.findall(r'<a class="catalogue-related__title" href="([^"]+)">', html)))
        return cache[b['id']]

    def test_related_books_never_cross_audiences_or_distant_ages(self):
        malos = {}
        for b in self.books:
            cats = {c['id'] for c in builder.categories(self.data, b)}
            for x in self.related(b):
                if set(x['autores']) & set(b['autores']):
                    continue
                other = {c['id'] for c in builder.categories(self.data, x)}
                pa, pb = builder.audience(cats), builder.audience(other)
                ages = builder.min_age(b), builder.min_age(x)
                if pa and pb and pa != pb:
                    motivo = f'relacionado con público distinto ({pa} / {pb})'
                elif None not in ages and abs(ages[0] - ages[1]) > 4:
                    motivo = f'relacionado con edad lejana ({ages[0]} / {ages[1]})'
                else:
                    continue
                # Los dos de la pareja: la cuarentena solo aparta el que cambió en esta carga.
                malos.setdefault(b['id'], f"{motivo}: {x['id']}")
                malos.setdefault(x['id'], f"{motivo}: {b['id']}")
        incumplen('relacionados del mismo público y edad cercana', malos)

    def test_otra_edicion_de_la_misma_obra_no_es_una_recomendacion(self):
        """r30 (02/12): «1984» de Orwell recomendaba sus otras dos ediciones; ni a sí misma ni dos veces la misma obra ajena."""
        def obra(b):
            # Regla propia: la colección («(Vintage)») no separa obras; un número («(Libro 2)») sí.
            return frozenset(b['autores']), builder.edition_key(b['titulo']), tuple(re.findall(r'\d+', b['titulo']))
        malos = {}
        for b in self.books:
            vistos = [obra(b)]
            for x in self.related(b):
                o = obra(x)
                if o in vistos:
                    malos.setdefault(b['id'], f"recomienda otra edición de la misma obra: {x['id']}")
                vistos.append(o)
        incumplen('relacionados sin otra edición de la misma obra', malos)

    def test_la_coleccion_no_separa_obras_y_la_entrega_si(self):
        data = {'categorias': [{'id': 'distopia', 'nombre': 'Distopía', 'tipo': 'genero', 'orden': 1}], 'libros': []}
        template = self.books[0]
        def book(i, titulo, autor):
            return {**template, 'id': i, 'slug': i, 'titulo': titulo, 'autores': [autor], 'categorias': ['distopia']}
        data['libros'] = [book('a', '1984 (Austral Mínima)', 'Orwell'), book('b', '1984 (Vintage)', 'Orwell'),
                          book('c', '1984 (Áncora & Delfín)', 'Orwell'), book('d', 'Saga (Libro 1)', 'Orwell'),
                          book('e', 'Saga (Libro 2)', 'Orwell'), book('f', 'Saga (Bolsillo)', 'Orwell')]
        original = builder.categories
        builder.categories = lambda d, b, index=None: [c for c in d['categorias'] if c['id'] in b['categorias']]
        try:
            html = builder.related_books(data, data['libros'][0])
        finally:
            builder.categories = original
        self.assertNotIn('/b/', html)
        self.assertNotIn('/c/', html)
        self.assertIn('/d/', html)
        self.assertIn('/e/', html, 'otra entrega numerada es otra obra')

    def test_rare_shared_categories_outrank_common_ones(self):
        """Con «Romance» y «Hockey» delante, gana quien comparte «Hockey» aunque su título vaya después en el alfabeto."""
        data = {'categorias': [{'id': 'romance', 'nombre': 'Romance', 'tipo': 'genero', 'orden': 1},
                               {'id': 'hockey', 'nombre': 'Hockey', 'tipo': 'tematica', 'orden': 2}], 'libros': []}
        template = self.books[0]
        book = lambda i, titulo, cats: {**template, 'id': i, 'slug': i, 'titulo': titulo, 'autores': [i], 'categorias': cats}
        data['libros'] = [book('a', 'Origen', ['romance', 'hockey']), book('b', 'Zeta sobre hielo', ['hockey']),
                          *[book(f'r{n}', f'A romance {n}', ['romance']) for n in range(6)]]
        original = builder.categories
        builder.categories = lambda d, b, index=None: [c for c in d['categorias'] if c['id'] in b['categorias']]
        try:
            html = builder.related_books(data, data['libros'][0])
        finally:
            builder.categories = original
        self.assertLess(html.index('Zeta sobre hielo'), html.index('A romance '))

    def test_cada_recomendacion_dice_por_que(self):
        """Motivo visible y en texto (no enlace): mismo autor o la categoría compartida más rara (SEO P1, 08/12)."""
        data = {'categorias': [{'id': 'romance', 'nombre': 'Romance', 'tipo': 'genero', 'orden': 1},
                               {'id': 'hockey', 'nombre': 'Hockey', 'tipo': 'tematica', 'orden': 2}], 'libros': []}
        template = self.books[0]

        def book(i, titulo, autor, cats):
            return {**template, 'id': i, 'slug': i, 'titulo': titulo, 'autores': [autor], 'categorias': cats}
        data['libros'] = [book('a', 'Origen', 'Ana', ['romance', 'hockey']), book('b', 'Hielo', 'Bea', ['hockey']),
                          book('c', 'Segunda', 'Ana', ['romance']),
                          *[book(f'r{n}', f'Romance {n}', f'Autora {n}', ['romance']) for n in range(4)]]
        original = builder.categories
        builder.categories = lambda d, b, index=None: [c for c in d['categorias'] if c['id'] in b['categorias']]
        try:
            html = builder.related_books(data, data['libros'][0])
        finally:
            builder.categories = original
        motivos = {}
        for card in html.split('<li>')[1:]:
            title = re.search(r'<a class="catalogue-related__title" href="[^"]+">([^<]+)</a>', card)[1]
            why = re.search(r'catalogue-related__why">([^<]+)</p>', card)
            motivos[title] = why[1] if why else None
        # D2: el bloque del autor no repite «Del mismo autor»; los parecidos sí dicen por qué.
        self.assertIsNone(motivos.get('Segunda', 'falta'))
        self.assertEqual(motivos.get('Hielo'), 'Comparte «Hockey»')
        romances = {why for title, why in motivos.items() if title.startswith('Romance ')}
        self.assertEqual(romances, {'Comparte «Romance»'})
        self.assertNotIn('<a', ''.join(re.findall(r'catalogue-related__why">(.*?)</p>', html)))

    def fake(self, rows, cats=('romance',)):
        data = {'categorias': [{'id': c, 'nombre': c.title(), 'tipo': 'genero', 'orden': n} for n, c in enumerate(cats)],
                'libros': []}
        template = self.books[0]
        data['libros'] = [{**template, 'id': i, 'slug': i, 'titulo': t, 'autores': [a], 'categorias': list(cats)}
                          for i, t, a in rows]
        return data

    def render(self, data, book=None):
        original = builder.categories
        builder.categories = lambda d, b, index=None: [c for c in d['categorias'] if c['id'] in b['categorias']]
        try:
            return builder.related_books(data, book or data['libros'][0])
        finally:
            builder.categories = original

    def test_bloques_del_autor_y_parecidos_por_separado(self):
        """D2: «Más libros de X» solo con el autor, «Libros parecidos» solo con otros y como mucho 2 por autor."""
        rows = [('a', 'Origen', 'Ana'), ('b', 'Segunda', 'Ana'), ('c', 'Tercera', 'Ana'),
                *[(f'p{n}', f'Prolífica {n}', 'Pía') for n in range(5)], ('o', 'Otra voz', 'Olga')]
        html = self.render(self.fake(rows))
        mine, _, similar = html.partition('id="related-books"')
        self.assertIn('Más libros de Ana', mine)
        self.assertIn('Segunda', mine)
        self.assertNotIn('Prolífica', mine)
        self.assertIn('Libros parecidos', similar)
        self.assertNotIn('Segunda', similar)
        self.assertEqual(similar.count('">Prolífica'), 2)
        self.assertIn('Otra voz', similar)

    def test_a_igual_puntuacion_no_gana_siempre_el_alfabeto(self):
        """D2: el empate se rota por ficha (fijo y determinista): no todas las fichas muestran «A…» primero."""
        rows = [*[(f'f{n}', f'Ficha {n}', f'Autora F{n}') for n in range(12)],
                *[(f'c{n}', f'{chr(65 + n)} candidato', f'Autor C{n}') for n in range(26)]]
        data = self.fake(rows)
        firsts = set()
        for n in range(12):
            html = self.render(data, data['libros'][n])
            self.assertEqual(html, self.render(data, data['libros'][n]), 'el orden es estable entre ejecuciones')
            firsts.add(re.search(r'<a class="catalogue-related__title" href="[^"]+">([^<]+)</a>', html)[1])
        self.assertGreater(len(firsts), 3)

    def test_bloque_vacio_no_se_pinta(self):
        html = self.render(self.fake([('a', 'Origen', 'Ana'), ('o', 'Otra voz', 'Olga')]))
        self.assertNotIn('Más libros de', html)
        self.assertIn('Libros parecidos', html)

    def test_la_serie_no_se_repite_en_el_bloque_del_autor(self):
        rows = [('a', 'Saga (Libro 1)', 'Ana'), ('b', 'Saga (Libro 2)', 'Ana'), ('c', 'Suelto', 'Ana')]
        data = self.fake(rows)
        original = builder.book_series
        builder.book_series = lambda d, b: ({'nombre': 'Saga'}, [(1, d['libros'][0]), (2, d['libros'][1])])
        try:
            html = self.render(data)
        finally:
            builder.book_series = original
        self.assertNotIn('Saga (Libro 2)', html)
        self.assertIn('Suelto', html)

    def test_la_ficha_dice_que_entrega_es_y_por_cual_empezar(self):
        uno = {'id': 'a', 'titulo': 'Saga 1: El comienzo', 'slug': 'saga-1', 'isbn13': '9780000000001'}
        dos = {'id': 'b', 'titulo': 'Saga 2: La vuelta', 'slug': 'saga-2', 'isbn13': '9780000000002'}
        tres = {'id': 'c', 'titulo': 'Saga 3', 'slug': 'saga-3', 'isbn13': '9780000000003'}
        serie = lambda *e: (lambda d, b: ({'nombre': 'Saga & Co'}, list(e)))  # noqa: E731
        original = builder.book_series
        try:
            builder.book_series = serie((1, uno), (2, dos))
            primera, segunda = builder.series_mention({}, uno), builder.series_mention({}, dos)
            builder.book_series = serie((2, dos), (3, tres))
            sin_primera = builder.series_mention({}, tres)
            builder.book_series = lambda d, b: (None, [])
            suelto = builder.series_mention({}, uno)
        finally:
            builder.book_series = original
        self.assertIn('Libro 1 de la serie «Saga &amp; Co»', primera)
        self.assertIn('href="#series-books"', primera)
        self.assertNotIn('el primero es', primera)
        self.assertIn('Libro 2 de la serie', segunda)
        self.assertIn('el primero es <a href="' + builder.url(uno) + '">', segunda)
        self.assertIn('Libro 3', sin_primera)
        self.assertNotIn('el primero es', sin_primera, 'la entrega 1 no está en el catálogo: no se inventa')
        self.assertEqual(suelto, '')

    def test_la_serie_ofrece_comprar_solo_la_siguiente_o_la_primera(self):
        uno, dos, tres, cinco = ({'id': i, 'titulo': t} for i, t in (('a', 'Uno'), ('b', 'Dos'), ('c', 'Tres'), ('e', 'Cinco')))
        full = [(1, uno), (2, dos), (3, tres)]
        self.assertEqual(builder.series_pick(uno, full), (dos, 'Siguiente · libro 2'))
        self.assertEqual(builder.series_pick(dos, full), (tres, 'Siguiente · libro 3'))
        self.assertEqual(builder.series_pick(tres, full), (uno, 'Empieza por el libro 1'), 'en la última, la primera')
        hueco = [(1, uno), (3, tres), (5, cinco)]
        self.assertEqual(builder.series_pick(uno, hueco), (None, ''), 'la 3 no es la siguiente de la 1')
        self.assertEqual(builder.series_pick(cinco, [(3, tres), (5, cinco)]), (None, ''), 'sin la 1 no se inventa el inicio')
        # Catálogo real: una sola entrada con compra, dentro de la lista, con tag y rel de afiliado.
        saga = next(b for b in self.books if len(builder.book_series(self.data, b)[1]) >= 3
                    and builder.book_series(self.data, b)[1][0][1]['id'] == b['id'])
        html = builder.series_block(self.data, saga)
        self.assertEqual(html.count('data-series-offer'), 1)
        self.assertEqual(html.count('<ol>'), 1)
        self.assertNotIn('<ul', html, 'nada de tarjetas aparte que dupliquen la lista')
        for tag in re.findall(r'<a class="catalogue-buy-link catalogue-series__buy"[^>]+>', html):
            self.assertIn('tag=davidporto-21', tag)
            self.assertIn('rel="sponsored nofollow noopener noreferrer"', tag)
            self.assertRegex(tag, r'aria-label="Comprar «[^»]+» en Amazon')


class AboutAuthorTest(unittest.TestCase):
    BIO = ('Nació en Cartagena en 1951. Fue reportero de guerra durante veintiún años. ' + 'Palabra ' * 70 + 'final.')

    def author(self, **extra):
        return {'nombre': 'Ana Autora', 'slug': 'ana-autora', 'biografia_breve': self.BIO,
                'biografia_fuente_url': 'https://example.org/ana', 'biografia_fuente_nombre': 'Wikipedia',
                'biografia_fecha_revision': '2026-10-30', **extra}

    def test_frases_completas_dentro_del_limite(self):
        self.assertEqual(builder.sentences_within(self.BIO),
                         'Nació en Cartagena en 1951. Fue reportero de guerra durante veintiún años.')
        self.assertEqual(builder.sentences_within('Palabra ' * 70 + 'final.'), '')

    def test_cifras_iniciales_y_abreviaturas_no_cortan(self):
        bio = 'Vendió 3.000 ejemplares. La admiraba J. K. Rowling y la citó el Dr. Pérez. ' + 'Palabra ' * 70 + 'final.'
        self.assertEqual(builder.sentences_within(bio),
                         'Vendió 3.000 ejemplares. La admiraba J. K. Rowling y la citó el Dr. Pérez.')
        self.assertEqual(builder.sentences_within('Escribe (sobre todo) novela.  Vive en Lugo.'),
                         'Escribe (sobre todo) novela.  Vive en Lugo.')
        self.assertEqual(builder.sentences_within('Estudió en la UNED.Ha publicado dos libros.'),
                         'Estudió en la UNED.Ha publicado dos libros.')

    def test_bloque_con_fuente_licencia_y_enlace(self):
        html = builder.about_author({'autores': ['Ana Autora']}, [self.author()])
        self.assertIn('Sobre Ana Autora', html)
        self.assertIn('CC BY-SA 4.0', html)
        self.assertIn('30/10/2026', html)
        self.assertIn('Biografía y libros de Ana Autora', html)
        self.assertNotIn('Palabra', html)

    def test_sin_bloque_si_no_procede(self):
        self.assertEqual(builder.about_author({'autores': ['Ana Autora', 'Otra']}, [self.author()]), '')
        self.assertEqual(builder.about_author({'autores': ['Ana Autora']}, [self.author(entidad='organizacion')]), '')
        self.assertEqual(builder.about_author({'autores': ['Ana Autora']}, [self.author(biografia_breve='')]), '')
        self.assertEqual(builder.about_author({'autores': ['Varios autores']}, [self.author(nombre='Varios autores')]), '')


if __name__ == '__main__':
    unittest.main()
