"""Páginas de saga con orden de lectura (plan D4 de posicionamiento, tarea 6): /recomendaciones/sagas/<slug>/.

Contrato:
- salen de `saga_amazon` (serie y número que Amazon declara en la ficha o en la página de autor), con 3 o más
  entregas en castellano publicadas; con menos no hay página, ni enlace desde la ficha, ni entrada en el sitemap;
- las posiciones del orden de lectura van de 1 a N sin huecos ni duplicados (las varias ediciones de un número son
  una sola entrega) y el ItemList del JSON-LD es la misma lista, en el mismo orden, que el HTML;
- nunca se dice «saga completa» por el total que muestre Amazon (cambia cuando sale otro tomo);
- cada edición de una entrega enlaza a la página de su saga.
Libros sintéticos: se copia la forma de una ficha publicada y se cambian título, ISBN, autoría y saga.
"""
import copy
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_autores  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402

spec = importlib.util.spec_from_file_location('catalogue_builder_sagas', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec = importlib.util.spec_from_file_location('reading_amazon_audit_sagas', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
spec = importlib.util.spec_from_file_location('build_sitemap_sagas', ROOT / 'scripts/build-sitemap.py')
sitemap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sitemap)


def isbn13(n):
    base = '978999' + f'{n:06d}'
    check = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(base)) % 10) % 10
    return base + str(check)


class PaginasSagaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        real = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.shape = next(b for b in real['libros'] if b['estado'] == 'publicado' and b.get('idioma') == 'es'
                         and b.get('fecha_publicacion', '9999') < '2026-01-01' and not b.get('saga_amazon'))
        cls.template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        cls.counter = 0

    def book(self, title, saga, number, authors=('Autora Sintética',), total=None, idioma='es', fecha='2024-03-01'):
        type(self).counter += 1
        isbn = isbn13(self.counter)
        b = copy.deepcopy(self.shape)
        b.update({'id': 'isbn-' + isbn, 'isbn13': isbn, 'slug': builder.slugify(title) + '-' + isbn, 'titulo': title, 'autores': list(authors), 'idioma': idioma,
                  'fecha_publicacion': fecha, 'anio_publicacion': int(fecha[:4]),
                  'saga_amazon': {'nombre': saga, 'numero': number, **({'total': total} if total else {})}})
        return b

    def data(self, books):
        return {**{k: v for k, v in catalogue_store.load(ROOT / 'data/reading-catalogue.json').items() if k != 'libros'}, 'libros': books}

    def catalogue(self):
        books = [
            self.book('El faro 1: La llegada', 'El faro', 1),
            self.book('El faro 2: La tormenta', 'El faro', 2),
            self.book('El faro 2: La tormenta (bolsillo)', 'El faro', 2, fecha='2025-05-01'),
            self.book('El faro 4: El regreso', 'El faro', 4, total=4),
            self.book('The Lighthouse 3', 'El faro', 3, idioma='en'),  # no está en castellano: el 3 falta
            self.book('Dúo 1', 'Dúo', 1),
            self.book('Dúo 2', 'Dúo', 2),  # dos entregas: sin página
            self.book('Bosque 1', 'Bosque', 1, authors=('Otra Persona',), total=3),
            self.book('Bosque 2', 'Bosque', 2, authors=('Otra Persona',), total=3),
            self.book('Bosque 3', 'Bosque', 3, authors=('Otra Persona',), total=3),  # 3 de 3 según Amazon
            self.book('Bosque ajeno 1', 'Bosque', 1, authors=('Tercera Firma',)),  # homónima de otra autoría
            self.book('Bosque ajeno 2', 'Bosque', 2, authors=('Tercera Firma',)),
            self.book('Bosque ajeno 3', 'Bosque', 3, authors=('Tercera Firma',)),
        ]
        return books, self.data(books)

    def paginas(self, *tomos):
        """Páginas de «Niebla» con tomos (número, firma, total)."""
        books = [self.book(f'Niebla {n}', 'Niebla', n, authors=(firma,), total=total) for n, firma, total in tomos]
        return [[e['numero'] for e in s['entregas']] for s in builder.amazon_sagas(self.data(books))]

    def test_una_serie_repartida_en_dos_firmas_tiene_una_pagina(self):
        """«Bernie Gunther» salía dos veces: unos tomos los firmaba «Phillip Kerr» (02/01/2027)."""
        self.assertEqual(self.paginas((1, 'Ana Uno', 5), (2, 'Ana Uno', 5), (3, 'Ana Uno', 5), (4, 'Anna Uno', 5), (5, 'Anna Uno', 5)), [[1, 2, 3, 4, 5]])

    def test_dos_series_homonimas_no_se_juntan(self):
        iguales = [(n, firma, 3) for firma in ('Ana Uno', 'Berta Dos') for n in (1, 2, 3)]
        self.assertEqual(self.paginas(*iguales), [[1, 2, 3]] * 2, 'repiten número')
        self.assertEqual(self.paginas((1, 'Ana Uno', 6), (2, 'Ana Uno', 6), (3, 'Ana Uno', 6), (4, 'Berta Dos', 9), (5, 'Berta Dos', 9), (6, 'Berta Dos', 9)),
                         [[1, 2, 3], [4, 5, 6]], 'otro total')

    def test_positions_without_gaps_or_duplicates(self):
        books, data = self.catalogue()
        sagas = {s['slug']: s for s in builder.amazon_sagas(data)}
        self.assertEqual(set(sagas), {'el-faro', 'bosque', 'bosque-tercera-firma'})
        faro = sagas['el-faro']
        numbers = [x['numero'] for x in faro['entregas']]
        self.assertEqual(numbers, sorted(set(numbers)))
        self.assertEqual(numbers, [1, 2, 4])
        self.assertEqual(len(faro['entregas'][1]['ediciones']), 2)
        self.assertEqual(builder.saga_missing_numbers(faro), [3])
        html = builder.render_saga(faro, data, self.template)
        items = self.item_list(html)['itemListElement']
        self.assertEqual([i['position'] for i in items], list(range(1, len(items) + 1)))
        self.assertEqual(len({i['url'] for i in items}), len(items))
        self.assertIn('No están en el catálogo los libros 3 de esa numeración.', html)
        self.assertIn('Para empezar por el principio', html)
        late = {**faro, 'entregas': faro['entregas'][1:]}  # sin el libro 1: no se invita a «empezar por el principio»
        self.assertNotIn('Para empezar por el principio', builder.render_saga(late, data, self.template))

    def test_meta_description_is_a_whole_sentence_and_no_double_period(self):
        """QA de muestra 25/12: las 32 sagas publicadas cortaban la meta a media frase («…») y «Mar M. G.» salía con «..»."""
        books, data = self.catalogue()
        for saga in builder.amazon_sagas(data):
            html = builder.render_saga(saga, data, self.template)
            meta = re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
            self.assertLessEqual(len(meta), 160, saga['slug'])
            self.assertTrue(meta.endswith('.'), (saga['slug'], meta))
            self.assertIn('orden de lectura', meta)
        for name in ('Una saga con un nombre larguísimo que no cabe junto a tres autores en la meta', 'Corta'):
            text = builder.saga_meta_description(name, ['Mar M. G.', 'Otra Autora Con Nombre Largo', 'Y Un Tercero Más'], 12)
            self.assertLessEqual(len(text), 160)
            self.assertTrue(text.endswith('.'), text)
        saga = next(s for s in builder.amazon_sagas(data) if s['slug'] == 'el-faro')
        abbreviated = {**saga, 'autores': ['Mar M. G.']}
        html = builder.render_saga(abbreviated, data, self.template)
        self.assertNotIn('..', re.sub(r'<[^>]+>', '', html).replace('...', ''))

    def item_list(self, html):
        graphs = [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]
        return next(n for g in graphs for n in g.get('@graph', [g]) if n.get('@type') == 'ItemList')

    def test_item_list_matches_html(self):
        books, data = self.catalogue()
        for saga in builder.amazon_sagas(data):
            html = builder.render_saga(saga, data, self.template)
            listed = html.split('id="saga-orden"', 1)[1].split('id="saga-libros"', 1)[0]
            cards = re.findall(r'<a [^>]*href="(/recomendaciones/libros/[^"#]+/)"', listed)
            in_html = list(dict.fromkeys(cards))
            in_schema = [i['url'].removeprefix(builder.SITE) for i in self.item_list(html)['itemListElement']]
            self.assertEqual(in_html, in_schema, saga['slug'])
            self.assertEqual(self.item_list(html)['numberOfItems'], len(saga['entregas']))
            notes = re.findall(r'Libro (\d+) de la saga', listed)
            self.assertEqual([int(n) for n in notes], [x['numero'] for x in saga['entregas']])

    def test_fewer_than_three_entries_has_no_page_link_or_sitemap(self):
        books, data = self.catalogue()
        sagas = builder.amazon_sagas(data)
        self.assertNotIn('duo', {s['slug'] for s in sagas})
        self.assertFalse([e for e in builder.saga_registry_entries(sagas) if 'duo' in e['url']])
        duo = [b for b in books if b['saga_amazon']['nombre'] == 'Dúo']
        self.assertTrue(all('href="#saga-libros"' in builder.saga_link(data, b) for b in duo), 'sin página: a las portadas de su ficha')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for saga in sagas:
                page = root / builder.saga_url(saga).strip('/') / 'index.html'
                page.parent.mkdir(parents=True)
                page.write_text(builder.render_saga(saga, data, self.template), encoding='utf-8')
            stale = root / builder.SAGAS_BASE.strip('/') / 'duo' / 'index.html'  # la que bajó del mínimo
            stale.parent.mkdir(parents=True)
            stale.write_text(builder.saga_redirect(), encoding='utf-8')
            urls = [u for u in sitemap.collect_urls(root) if '/recomendaciones/sagas/' in u]
        self.assertEqual(sorted(urls), sorted(builder.SITE + builder.saga_url(s) for s in sagas))
        self.assertFalse([u for u in urls if '/duo/' in u])

    def test_never_says_complete_saga(self):
        books, data = self.catalogue()
        for saga in builder.amazon_sagas(data):
            html = builder.render_saga(saga, data, self.template)
            main = html.split('<main', 1)[1].split('</main>', 1)[0]
            self.assertNotRegex(main.casefold(), r'saga complet|completa|todos los libros de la saga|\bde 3\b|\bde 4\b', saga['slug'])

    def test_every_edition_links_to_its_saga(self):
        books, data = self.catalogue()
        for b in books:
            if b['saga_amazon']['nombre'] == 'El faro' and b['idioma'] == 'es':
                self.assertIn('href="/recomendaciones/sagas/el-faro/"', builder.saga_link(data, b), b['titulo'])
        english = next(b for b in books if b['idioma'] == 'en')
        self.assertEqual(builder.saga_link(data, english), '')

    def test_author_page_series_reach_books_without_overwriting_the_ficha(self):
        almacen = {'A1': {'libros': [
            {'asin': 'B0KINDLE01', 'formatos': {'paperback': '8445015257', 'kindle_edition': 'B0KINDLE01'},
             'serie': {'titulo': 'Trilogía', 'numero': 1, 'total': 3}},
            {'asin': '8401000000', 'serie': {'titulo': 'Sin número'}},
        ]}, 'A2': {'libros': [{'asin': '8445015257', 'serie': {'titulo': 'Otra', 'numero': 2}}]},
            'A3': {'libros': [{'asin': '8420000002', 'isbn13': '9788420000006', 'serie': {'titulo': 'Buena', 'numero': 2}}]}}
        sagas = amazon_autores.sagas_por_isbn(almacen)
        self.assertNotIn('9788445015258', sagas)  # dos tarjetas con series distintas: se descarta
        self.assertNotIn(amazon_autores.isbn_de_asin('8401000000'), sagas)  # sin número no hay orden
        self.assertEqual(sagas['9788420000006'], {'nombre': 'Buena', 'numero': 2})
        con = {'id': 'a', 'estado': 'publicado', 'isbn13': '9788420000006', 'saga_amazon': {'nombre': 'De la ficha', 'numero': 5}}
        sin = {'id': 'b', 'estado': 'publicado', 'isbn13': '9788420000006'}
        self.assertEqual(audit.apply_author_sagas([con, sin], sagas), 1)
        self.assertEqual(con['saga_amazon'], {'nombre': 'De la ficha', 'numero': 5})
        self.assertEqual(sin['saga_amazon'], {'nombre': 'Buena', 'numero': 2})

    def test_serie_sin_numero_de_amazon_tiene_pagina(self):
        """28/12: Amazon nombra la serie «La asistenta» y no numera sus libros; la ficha sí, por el título."""
        def libro(titulo, serie):
            b = self.book(titulo, serie or 'x', 1)
            b['saga_amazon'] = {'nombre': serie} if serie else None
            return b if serie else {k: v for k, v in b.items() if k != 'saga_amazon'}
        vendida = libro('La criada: el thriller viral', 'La criada')  # la edición que ya se vende no lleva número
        books = [vendida, libro('La criada (La criada 1)', 'La criada'), libro('Vuelve (La criada 2)', 'La criada'), libro('Vigila (La criada 3)', 'La criada'),
                 libro('Cumbres (Clásicos 1)', None), libro('Cumbres (Clásicos 9)', None), libro('Cumbres (Clásicos 40)', None)]
        sagas = builder.amazon_sagas(self.data(books))
        self.assertEqual([s['slug'] for s in sagas], ['la-criada'])
        self.assertEqual([x['numero'] for x in sagas[0]['entregas']], [1, 2, 3])
        self.assertIn(vendida['id'], [b['id'] for b in sagas[0]['entregas'][0]['ediciones']])

    def test_precio_de_toda_la_saga_solo_si_todas_lo_tienen(self):
        entrega = lambda *precios: {'ediciones': [{'formatos_compra': [{'formato': f, 'precio_centimos': c} for f, c in precios]}]}  # noqa: E731
        with mock.patch.object(builder, 'amazon_prices', lambda b: b['formatos_compra']):
            saga = {'entregas': [entrega(('tapa-dura', 2000), ('bolsillo', 1000), ('ebook', 500)), entrega(('tapa-blanda', 1500))]}
            self.assertEqual(builder.saga_precios(saga), [('en papel', 2500)])

    def test_que_tomos_trae_un_estuche(self):
        """Títulos reales de Amazon (28/12). Con la duda, ninguno: un estuche con otros libros no se puede comparar."""
        tomos = builder.orden_sagas.tomos_de_pack
        roja = [(1, 'Reina roja'), (2, 'Loba Negra'), (3, 'Rey blanco')]
        medialuna = [(1, 'Casa de tierra y sangre'), (2, 'Casa de cielo y aliento'), (3, 'Casa de llama y sombra')]
        after = [(1, 'After'), (2, 'After. En mil pedazos'), (3, 'After. Almas perdidas'), (4, 'After. Amor infinito')]
        numerada = lambda n: [(i, f'Tomo {i} con su título') for i in range(1, n + 1)]  # noqa: E731
        for titulo, saga, entregas, esperado in (
                ('Trilogía Reina Roja (edición pack con: Reina roja | Loba negra | Rey blanco) (Antonia Scott)', 'Antonia Scott', roja, [1, 2, 3]),
                ('Universo Reina roja (estuche con: Reina roja | Loba negra | Rey blanco | Cicatriz | El paciente)', 'Antonia Scott', roja, []),
                ('Estuche Ciudad Medialuna (contiene: Casa de tierra y sangre | Casa de cielo y aliento | Casa de llama y sombra)', 'Ciudad Medialuna', medialuna, [1, 2, 3]),
                ('Estuche After: Incluye After, After. En mil pedazos, After. Almas perdidas y After. Amor infinito: 2 (Bestseller)', 'After', after, [1, 2, 3, 4]),
                ('Estuche Boni vs. Mono 1-2', 'Boni vs. Mono', numerada(6), [1, 2]),
                ('Pack Serie larga 1-4', 'Serie larga', numerada(6), [1, 2, 3, 4]),
                ('Estuche El Rulas (1, 2, 3) (Jóvenes influencers)', 'El Rulas', numerada(5), [1, 2, 3]),
                ('Estuche El Rulas 1 + El Ruso 1 (Jóvenes influencers)', 'El Rulas', numerada(5), []),
                ('Anna Kadabra. Estuche Aventuras legendarias 1 y 2', 'Anna Kadabra', numerada(10), []),
                ('Anna Kadabra. Estuche Aventuras legendarias 1 y 2', 'Anna Kadabra. Aventuras legendarias', numerada(4), [1, 2]),
                ('Estuche Trilogía Culpables (Culpables) (Best Seller | Ficción)', 'Culpables', numerada(4), [1, 2, 3]),
                ('Estuche Harari (contiene: Sapiens | 21 lecciones para el siglo XXI | Homo Deus): La voz más influyente', 'Sapiens',
                 [(2, 'Homo Deus'), (3, '21 lecciones para el siglo XXI')], []),
                ('Pack Amanecer Rojo: Amanecer Rojo - Hijo Dorado - Mañana Azul (Novelas ficción)', 'Amanecer Rojo',
                 [(1, 'Amanecer Rojo I Deluxe Edition'), (2, 'Hijo dorado'), (3, 'Mañana azul')], []),
                ('Pack Dirty Diana (Novela)', 'Dirty Diana', numerada(3), [])):
            with self.subTest(titulo, saga=saga):
                self.assertEqual(tomos(titulo, saga, entregas), esperado)

    def test_la_frase_del_estuche_dice_lo_que_sale_a_cuenta(self):
        frase = builder.estuche_frase
        self.assertEqual(frase([1, 2], 'en papel', 3000, 3500).replace(chr(160), ' '), 'Los libros 1 y 2 en papel: 30,00 € el estuche y 35,00 € sueltos. Ahorras 5,00 € con el estuche.')
        self.assertIn('Sale mejor comprarlos sueltos', frase([1, 2], 'en papel', 3500, 3000))
        self.assertTrue(frase([1, 2], 'en Kindle', 3000, 3010).endswith(', casi lo mismo.'))

    def test_la_ficha_de_un_tomo_ofrece_su_estuche(self):
        estuche = {'id': 'isbn-pack', 'titulo': 'Estuche Faro', 'slug': 'estuche-faro'}
        with mock.patch.object(builder, 'estuche_de', lambda data: {'isbn-1': (estuche, [1, 2], 'en papel', 3000, 3500)}), \
                mock.patch.object(builder, 'url', lambda b: '/recomendaciones/libros/' + b['slug'] + '/'):
            html = builder.estuche_pregunta({'id': 'isbn-1', 'titulo': 'Faro 1'}, {'libros': []})
            self.assertIn('href="/recomendaciones/libros/estuche-faro/"', html)
            self.assertIn('Ahorras', html)
            self.assertEqual(builder.estuche_pregunta({'id': 'isbn-9', 'titulo': 'Otro'}, {'libros': []}), '')

    def test_indice_de_sagas_enlaza_todas(self):
        books, data = self.catalogue()
        sagas = builder.amazon_sagas(data)
        html = builder.render_sagas_index(sagas, data, self.template)
        for s in sagas:
            self.assertIn('href="' + builder.saga_url(s) + '"', html)
        self.assertEqual(self.item_list(html)['numberOfItems'], len(sagas))

    def test_saga_paths_are_publishable(self):
        self.assertIn("'recomendaciones/sagas/index.html'", (ROOT / 'scripts/ci_content_lane.py').read_text(encoding='utf-8'))
        refresh = importlib.util.spec_from_file_location('publish_reading_refresh_sagas', ROOT / 'scripts/publish-reading-refresh.py')
        publisher = importlib.util.module_from_spec(refresh)
        refresh.loader.exec_module(publisher)
        self.assertTrue(publisher.allowed_path('recomendaciones/sagas/el-faro/index.html'))

    def test_revision_25_12_hueco_por_titulo_subserie_pack_y_grafia(self):
        """Revisión de sagas (25/12/2026): un tomo del catálogo sin serie de Amazon cuyo título dice la serie y un
        número que falta ocupa el hueco; la subserie que Amazon numera igual que la serie, los estuches y otra autoría
        no; «Bilogía Oscuridad» y «Oscuridad» son una sola saga."""
        sin_amazon = self.book('Diario 2: días de perros', 'x', 0)
        sin_amazon.pop('saga_amazon')
        ajeno = self.book('Diario 4 de otra persona', 'x', 0, authors=('Otra Persona',))
        ajeno.pop('saga_amazon')
        no_llena = self.book('Diario 1: edición especial', 'x', 0)
        no_llena.pop('saga_amazon')
        books = [self.book('Diario 1', 'Diario', 1), self.book('Diario 3', 'Diario', 3), self.book('Diario 5', 'Diario', 5),
                 self.book('Diario. Misiones especiales 1', 'Diario', 1), self.book('Estuche Diario 1 a 3', 'Diario', 6),
                 sin_amazon, ajeno, no_llena,
                 self.book('Sombra', 'Bilogía Oscuridad', 1), self.book('Luz', 'Oscuridad', 2), self.book('Gris', 'Oscuridad', 3)]
        sagas = {s['slug']: s for s in builder.build_amazon_sagas(books, '2026-12-25')}
        self.assertEqual(set(sagas), {'diario', 'oscuridad'})
        self.assertEqual({x['numero']: [b['titulo'] for b in x['ediciones']] for x in sagas['diario']['entregas']},
                         {1: ['Diario 1'], 2: ['Diario 2: días de perros'], 3: ['Diario 3'], 5: ['Diario 5']})
        self.assertEqual([x['numero'] for x in sagas['oscuridad']['entregas']], [1, 2, 3])


    def test_un_solo_tomo_de_amazon_y_los_demas_por_titulo_hacen_saga(self):
        """«Blue Exorcist»: Amazon numeraba el 1 y seis tomos más solo por el título (26/12/2026)."""
        def suelto(titulo, autores=('Autora Sintética',)):
            b = self.book(titulo, 'x', 0, authors=autores)
            b.pop('saga_amazon')
            return b
        books = [self.book('Exorcista 1', 'Exorcista', 1), suelto('Exorcista 2'), suelto('Exorcista 3'),
                 self.book('Otra 1', 'Otra', 1), suelto('Otra 2', ('Alguien Más',)), suelto('Otra 3', ('Alguien Más',))]
        self.assertEqual([(s['slug'], [x['numero'] for x in s['entregas']]) for s in builder.build_amazon_sagas(books, '2026-12-26')],
                         [('exorcista', [1, 2, 3])])

    def test_la_ficha_de_un_tomo_que_entra_por_titulo_se_pinta(self):
        """25/12: 17 fichas sin `saga_amazon` entraron en su saga por el título y el despliegue cayó con KeyError."""
        tomo = self.book('Diario 2: días de perros', 'x', 0)
        tomo.pop('saga_amazon')
        books = [self.book('Diario 1', 'Diario', 1), tomo, self.book('Diario 3', 'Diario', 3), self.book('Diario 4', 'Diario', 4)]
        saga = builder.build_amazon_sagas(books, '2026-12-25')[0]
        self.assertEqual(builder.saga_number_of(saga, tomo), 2)

    def test_la_saga_dice_que_entra_en_la_suscripcion(self):
        books, data = self.catalogue()
        saga = next(s for s in builder.amazon_sagas(data) if s['nombre'] == 'El faro')
        for e in (e for x in saga['entregas'] for e in x['ediciones']):
            e['formatos_en_suscripcion'] = {}
        self.assertEqual(builder.saga_suscripcion(saga), [])
        hoy = builder.HOY or builder.site_clock.site_today().isoformat()
        for x in saga['entregas']:
            x['ediciones'][0]['formatos_en_suscripcion'] = {'ebook': hoy}
        saga['entregas'][0]['ediciones'][0]['formatos_en_suscripcion']['audiolibro'] = hoy
        (_, texto), = builder.saga_suscripcion(saga)
        self.assertIn(f'Los {len(saga["entregas"])} libros están incluidos en Kindle+', texto)
        self.assertIn('en la suscripción de Audible está el libro 1;'.lower(), texto.lower())

    def test_la_ficha_dice_que_libro_va_despues(self):
        books, data = self.catalogue()
        faro = {b['saga_amazon']['numero']: b for b in books if b['saga_amazon']['nombre'] == 'El faro' and b['idioma'] == 'es'}
        siguiente = builder.saga_siguiente(data, faro[1])['libro']
        for html in (builder.siguiente_pregunta(faro[1], data), builder.saga_link(data, faro[1])):
            self.assertIn('href="' + builder.url(siguiente) + '"', html)
        # Falta el 3: del 2 no se dice que siga el 4; y el último no tiene siguiente
        for b in (faro[2], faro[4]):
            self.assertEqual(builder.siguiente_pregunta(b, data), '')
            self.assertNotIn('Siguiente', builder.saga_link(data, b))

    def test_casilla_sagas_y_orden_de_sus_resultados(self):
        """David, 25/12: «un filtro que ponga Sagas, igual que ediciones especiales». La tarjeta lleva nombre y puesto."""
        books, data = self.catalogue()
        indice = builder.saga_index(data)
        faro = [b for b in books if b['saga_amazon']['nombre'] == 'El faro' and b['idioma'] == 'es']
        try:
            builder.EN_SAGA.update({i: f'{n}|{p:04d}' for i, (n, _, p) in indice.items()})
            en_orden = sorted(faro, key=lambda b: builder.EN_SAGA[b['id']])
            self.assertEqual([b['saga_amazon']['numero'] for b in en_orden], [1, 2, 2, 4])
            for b in faro:
                self.assertIn(('saga', builder.DE_SAGA), builder.extra_tokens(b))
                self.assertIn(('data-saga', builder.EN_SAGA[b['id']]), builder.card_attr_pairs(b, [], ''))
        finally:
            builder.EN_SAGA.clear()
        self.assertNotIn(('saga', builder.DE_SAGA), builder.extra_tokens(faro[0]))
        self.assertIn('saga', builder.CATALOGUE_INDEX_COLS)

    def test_estantes_de_saga_en_autor_y_sello(self):
        books, data = self.catalogue()
        html = builder.saga_shelves(data, [b for b in books if 'Autora Sintética' in b['autores']])
        self.assertIn('Saga El faro', html)
        self.assertNotIn('Bosque', html)
        self.assertIn('">Orden de lectura de «El faro»</a>', html)  # la ficha del autor lleva a la página de su saga
        self.assertEqual(builder.saga_shelves(data, []), '')
        self.assertLessEqual(builder.saga_shelves(data, books, 1).count('</h2>'), 1)


    def test_homonimas_mal_atribuidas_y_misma_persona(self):
        """Carga del 26/12: «Mile High» de Riordan (dato erróneo de Amazon) y «Vicente Raga» / «Vicente Raga Segarra»
        daban dos páginas con el mismo título cada una."""
        una, otra = ('Liz Prueba',), ('Rick Prueba',)
        books = [self.book(f'Rozando el cielo {n} (Mile High {n})', 'Mile High', n, authors=una) for n in (1, 2, 3)]
        books += [self.book(f'Los héroes del Olimpo {n}', 'Mile High', n, authors=otra) for n in (1, 2, 3)]
        books += [self.book(f'Las doce puertas {n}', 'Las doce puertas', n, authors=('Vicente Raga',)) for n in (1, 2, 3)]
        books += [self.book(f'Las doce puertas libro {n}', 'Las doce puertas', n, authors=('Vicente Raga Segarra',)) for n in (3, 4, 5)]
        books += [self.book(f'Norte {n}', 'Norte', n, authors=(quien,)) for quien in ('Ana Prueba', 'Luis Prueba') for n in (1, 2, 3)]
        data = self.data(books)
        sagas = {s['slug']: s for s in builder.amazon_sagas(data)}
        self.assertEqual(sorted(sagas), ['las-doce-puertas', 'los-heroes-del-olimpo', 'mile-high', 'norte', 'norte-luis-prueba'])
        self.assertEqual(sagas['los-heroes-del-olimpo']['autores'], ['Rick Prueba'])
        self.assertEqual(sagas['mile-high']['autores'], ['Liz Prueba'])
        self.assertEqual(len(sagas['las-doce-puertas']['entregas']), 5)
        titulos = [re.search('<title>(.*?)</title>', builder.render_saga(s, data, self.template))[1] for s in sagas.values()]
        self.assertEqual(len(set(titulos)), len(titulos), titulos)


if __name__ == '__main__':
    unittest.main()
