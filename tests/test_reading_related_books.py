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
import portada_provisional  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_related', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class RelatedBooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = [b for b in cls.data['libros'] if portada_provisional.en_la_web(b)]
        cls.by_url = {builder.url(b): b for b in cls.books}
        builder.index_categories(cls.data, reparto=True)  # sin índice, cada ficha recorre todas las relaciones: minutos
        # Dos recorridos del catálogo entero pedían el mismo ranking por libro (2N); los datos no cambian entre
        # tests, así que se calcula una vez (CI-019 de la auditoría de Actions, 177 s el fichero en #1881).
        cls._related_cache = {}

    def related(self, b):
        cache = type(self)._related_cache
        if b['id'] not in cache:
            html = builder.related_books(self.data, b)
            cache[b['id']] = tuple(self.by_url[u] for u in dict.fromkeys(re.findall(r'<a href="([^"]+)">', html)))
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

    def test_la_edicion_dentro_del_parentesis_de_la_saga_no_borra_el_tomo(self):
        """27/12: «(Trilogía Original Mistborn: edición ilustrada 1)» perdía el 1 y se recomendaba junto al tomo 1 normal."""
        def obra(titulo):
            return builder.related_work({'autores': ['Brandon Sanderson'], 'titulo': titulo})
        normal = obra('Nacidos de la bruma (Trilogía Original Mistborn 1): El Imperio Final')
        self.assertEqual(normal, obra('Nacidos de la bruma (Trilogía Original Mistborn: edición ilustrada 1): El imperio final'))
        self.assertEqual(obra('Harry Potter y el misterio del príncipe (Harry Potter 6)'),
                         obra('Harry Potter y el misterio del príncipe (Harry Potter edición con ilustraciones de Xavier Bonet 6)'))
        self.assertNotEqual(obra('Saga (Saga: edición ilustrada 1)'), obra('Saga (Saga: edición ilustrada 2)'))
        self.assertEqual(obra('Dune (Edición especial 2024)'), obra('Dune (Bolsillo)'))

    def test_la_coleccion_no_separa_obras_y_la_entrega_si(self):
        data = {'categorias': [{'id': 'distopia', 'nombre': 'Distopía', 'tipo': 'genero', 'orden': 1}], 'libros': []}
        template = self.books[0]
        def book(i, titulo, autor):
            return {**template, 'id': i, 'slug': i, 'titulo': titulo, 'autores': [autor], 'categorias': ['distopia']}
        data['libros'] = [book('a', '1984 (Austral Mínima)', 'Orwell'), book('b', '1984 (Vintage)', 'Orwell'),
                          book('c', '1984 (Áncora & Delfín)', 'Orwell'), book('d', 'Saga (Libro 1)', 'Otro'),
                          book('e', 'Saga (Libro 2)', 'Otro'), book('f', 'Saga (Bolsillo)', 'Otro')]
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

    def test_el_numero_de_coleccion_no_hace_de_otra_edicion_otra_obra(self):
        """16/12 (ronda sagas, samuel91): 15 fichas recomendaban otra edición de sí mismas porque un número de colección
        entre paréntesis («(Game Changers 1)», «(13/20)», «(Books4pocket narrativa)») las separaba de la edición sin él."""
        data = {'categorias': [{'id': 'novela', 'nombre': 'Novela', 'tipo': 'genero', 'orden': 1},
                               {'id': 'drama', 'nombre': 'Drama', 'tipo': 'genero', 'orden': 2}], 'libros': []}
        template = self.books[0]
        def book(i, titulo, autor, cat='novela'):
            return {**template, 'id': i, 'slug': i, 'titulo': titulo, 'autores': [autor], 'categorias': [cat]}
        data['libros'] = [book('a', 'Cambiar el juego (Game Changers 1)', 'Elle'), book('b', 'Cambiar el juego (Best Seller)', 'Elle'),
                          book('c', 'El maestro (13/20)', 'Elle'), book('d', 'El maestro (Edición conmemorativa) (Contemporánea)', 'Elle'),
                          book('e', 'El sonido (Books4pocket narrativa)', 'Elle'), book('f', 'El sonido (Titania fresh)', 'Elle'),
                          book('g', 'Saga (Libro 1)', 'Otro', 'drama'), book('h', 'Saga (Libro 2)', 'Otro2', 'drama')]
        original = builder.categories
        builder.categories = lambda d, b, index=None: [c for c in d['categorias'] if c['id'] in b['categorias']]
        try:
            vecinos = {i: builder.related_books(data, next(b for b in data['libros'] if b['id'] == i)) for i in 'acegh'}
        finally:
            builder.categories = original
        self.assertNotIn('/b/', vecinos['a'], 'otra edición con y sin número de colección')
        self.assertNotIn('/d/', vecinos['c'], 'fracción de colección «13/20»')
        self.assertNotIn('/f/', vecinos['e'], 'dígito pegado a la palabra «Books4pocket»')
        self.assertIn('/h/', vecinos['g'], 'dos entregas numeradas siguen siendo dos obras')
        self.assertIn('/g/', vecinos['h'])

    def test_ninguna_ficha_recomienda_otra_edicion_de_si_misma(self):
        malos = {}
        for b in self.books:
            propio = builder.related_work(b)
            for x in self.related(b):
                if x['id'] != b['id'] and builder.same_work_as(propio, builder.related_work(x)):
                    malos.setdefault(b['id'], f"recomienda otra edición de sí misma: {x['id']}")
        incumplen('relacionados sin otra edición del propio libro', malos)

    def test_marca_de_edicion_entre_corchetes_no_borra_el_numero_de_la_serie(self):
        """#2635 (22/12): «(Saga [edición ilustrada] 3)» perdía el 3 y pasaba por otra obra que «(Saga 3)»."""
        def obra(t):
            return builder.related_work({'autores': ['Autora Uno'], 'titulo': t})
        self.assertEqual(obra('El tomo tercero (Saga [edición con portada nueva] 3)'), obra('El tomo tercero (Saga 3)'))
        self.assertNotEqual(obra('El tomo tercero (Saga [edición con portada nueva] 3)'), obra('El tomo tercero (Saga 4)'))
        self.assertEqual(builder.edition_subject('Obra (Bolsillo)'), '')

    def test_la_posicion_en_la_saga_distingue_entradas_con_la_misma_clave(self):
        saga = {'nombre': 'JSA', 'libros': ['JSA de Geoff Johns', 'Justice Society of America (2007)', 'Justice Society of America (2022)']}
        self.assertEqual(builder.saga_position(saga, 'Justice Society of America (2022)'), 2)
        self.assertEqual(builder.saga_position(saga, 'Justice Society of America (2007) (DC Black Label)'), 1)
        self.assertEqual(builder.saga_position(saga, 'Justice Society of America'), 1, 'sin pista, la primera')
        self.assertEqual(builder.saga_position(saga, 'JSA de Geoff Johns'), 0)
        self.assertIsNone(builder.saga_position(saga, 'Otro libro'))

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
        self.assertLess(html.index('Zeta sobre hielo'), html.index('A romance 0'))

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
        motivos = dict(re.findall(r'<a href="[^"]+">.*?([^>]+)</a>.*?catalogue-related__why">([^<]+)</p>', html))
        self.assertEqual(motivos.get('Segunda'), 'Del mismo autor')
        self.assertEqual(motivos.get('Hielo'), 'Comparte «Hockey»')
        self.assertEqual(motivos.get('Romance 0'), 'Comparte «Romance»')
        self.assertNotIn('<a', ''.join(re.findall(r'catalogue-related__why">(.*?)</p>', html)))

    def test_reciprocos_suben_entrantes_sin_dejar_huerfanos(self):
        pool = builder.related_pool(self.data)
        final = builder.related_reciprocal(self.data, pool)
        base = pool['base']

        def entrantes(listas):
            n = {b['id']: 0 for b in self.books}
            for picks in listas:
                for c in picks:
                    n[c['id']] += 1
            return n
        antes, despues = entrantes(base.values()), entrantes(p for p, _ in final.values())
        for b in self.books:
            picks = final[b['id']][0]
            ids = [c['id'] for c in picks]
            self.assertLessEqual(len(ids), builder.RELATED_LIMIT, b['id'])
            self.assertEqual(len(ids), len(set(ids)), b['id'])
            self.assertNotIn(b['id'], ids)
            self.assertEqual(len(ids), len(base[b['id']]), 'los reciprocos sustituyen, no amplian ni vacian')
        huerfanos = [i for i in antes if antes[i] > 0 and despues[i] == 0]
        self.assertEqual(huerfanos, [], 'la reciprocidad no puede dejar un libro sin entrantes')
        debiles = lambda n: sum(1 for v in n.values() if v <= 1)
        self.assertLessEqual(debiles(despues), debiles(antes))

    def test_la_puntuacion_compartida_da_el_mismo_hash_que_la_ficha_a_ficha(self):
        """related_reciprocal comparte la puntuación entre libros con la misma clave (16/12/2026, era la fase
        dominante del build): sobre una muestra, carrusel y afines salen idénticos a calcular cada ficha sola."""
        import hashlib
        pool = builder.related_pool(self.data)
        builder.related_reciprocal(self.data, pool)
        muestra = self.books[::40]

        def huella(fila):
            h = hashlib.sha256()
            for b in muestra:
                picks, wider = fila(b)
                h.update(repr((b['id'], [c['id'] for c in picks], [c['id'] for c in wider])).encode())
            return h.hexdigest()

        def sola(b):
            wider = []
            return builder._related_base(self.data, b, wider=wider)[0], wider
        self.assertGreater(len(muestra), 100)
        self.assertEqual(huella(lambda b: (pool['base'][b['id']], pool['wider'][b['id']])), huella(sola))

    def test_los_libros_cedidos_estan_entre_los_afines_del_reforzado(self):
        pool = builder.related_pool(self.data)
        final = builder.related_reciprocal(self.data, pool)
        base = {i: {c['id'] for c in picks} for i, picks in pool['base'].items()}
        nuevos = [(a, c['id']) for a, (picks, _) in final.items() for c in picks if c['id'] not in base[a]]
        for host, weak in nuevos:
            self.assertIn(host, {c['id'] for c in pool['wider'][weak]}, f'{host} recomienda a {weak} sin ser afin suyo')
        cedidos = {}
        for host, _ in nuevos:
            cedidos[host] = cedidos.get(host, 0) + 1
        self.assertLessEqual(max(cedidos.values(), default=0), builder.RELATED_RECIPROCAL)

    def test_reforzar_no_mezcla_publicos_ni_series_y_pide_dos_categorias(self):
        pool = builder.related_pool(self.data)
        final = builder.related_reciprocal(self.data, pool)
        by_id = {b['id']: b for b in self.books}
        base = {i: {c['id'] for c in picks} for i, picks in pool['base'].items()}
        for host, (picks, _) in final.items():
            for c in picks:
                if c['id'] in base[host] or set(by_id[host]['autores']) & set(c['autores']):
                    continue
                ph, pw = pool['publics'][host], pool['publics'][c['id']]
                self.assertFalse(ph != pw and ('infantil' in (ph, pw) or (ph and pw)), f'{host} -> {c["id"]} cruza publicos')
                self.assertGreaterEqual(len(pool['cats'][host] & pool['cats'][c['id']]), 2, f'{host} -> {c["id"]}')
                key = builder.series_key(c)
                self.assertTrue(key is None or key != builder.series_key(by_id[host]), f'{host} -> {c["id"]} misma serie')

    def test_series_key_agrupa_tomos(self):
        k = lambda t: builder.series_key({'titulo': t, 'autores': ['A']})
        self.assertEqual(k('Fire Force 22'), k('Fire Force 20'))
        self.assertEqual(k('Princess Jellyfish n.º 08/09: 8 (Manga Josei)'), k('Princess Jellyfish n.º 09/09: 9 (Manga Josei)'))
        self.assertIsNone(k('Coraline'))
        self.assertIsNone(k('1984'))


if __name__ == '__main__':
    unittest.main()
