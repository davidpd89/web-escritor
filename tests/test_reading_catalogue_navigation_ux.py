"""Usabilidad del catálogo: compra junto a la cabecera, edades ordenadas y precios por formato.

Usa datos y plantillas reales; sin peticiones HTTP.
"""
import importlib.util
import json
import re
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reading_catalogue_navigation_ux", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class CatalogueNavigationUX(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / "data/reading-catalogue.json")
        # Índice y derivados como en main(): sin él, cada una de las ~180 páginas recalculaba categorías y recuentos
        # para todo el catálogo y este fichero tardaba 28 min, la ruta crítica de la puerta (03/12).
        builder.index_categories(cls.data)
        cls.template = (ROOT / "scripts/templates/reading-catalogue.html.tmpl").read_text(encoding="utf-8")
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS.update(builder.load_own_texts(ROOT))
        cls.books = builder.validate(cls.data, ROOT)
        # Sin el índice de main(), cada tarjeta recalcula las categorías activas: 181 páginas × 10 s = 30 min.
        builder.index_categories(cls.data)
        cls.hub = '\n'.join(builder.render_hub_pages(cls.data, cls.books, cls.template))

    def test_amazon_box_follows_the_heading_before_the_orientation_texts(self):
        priced = [b for b in self.books if builder.amazon_prices(b) and 'catalogue-own-text' in builder.own_text_section(b, self.data)]
        self.assertTrue(priced)
        for b in priced[:20]:
            html = builder.render_book(self.data, b, self.template)
            heading_end = html.index('</header>', html.index('catalogue-book-heading'))
            formats, buy = html.index('catalogue-formats', heading_end), html.index('catalogue-buy-link', heading_end)
            self.assertLess(buy, formats, f'{b["id"]}: el botón de compra va antes que «Formatos y precios» (D2)')
            self.assertLess(max(formats, buy), html.index('catalogue-own-text'), b['id'])
            self.assertLess(max(formats, buy), html.index('data-catalogue-description'), b['id'])

    def test_second_buy_button_closes_the_text_with_the_same_destination(self):
        bought = [b for b in self.books if builder.amazon_destination(b)]
        self.assertTrue(bought)
        for b in bought[:20]:
            html = builder.render_book(self.data, b, self.template)
            again = html.index('catalogue-buy-again')
            self.assertEqual(html.count('catalogue-buy-again'), 1, b['id'])
            self.assertLess(html.index('data-catalogue-description'), again, f'{b["id"]}: tras la sinopsis')
            self.assertLess(again, html.index('</article>'), f'{b["id"]}: antes de series y afines')
            first = re.search(r'<a class="catalogue-buy-link" href="([^"]+)"', html).group(1)
            second = re.search(r'catalogue-buy-again"><a class="catalogue-buy-link" href="([^"]+)"', html).group(1)
            self.assertEqual(first, second, b['id'])

    def test_edition_data_open_right_after_the_synopsis(self):
        for b in [b for b in self.books if b.get('isbn13')][:20]:
            html = builder.render_book(self.data, b, self.template)
            self.assertEqual(html.count('data-edition-data open'), 1, b['id'])
            datos = html.index('data-edition-data')
            self.assertLess(html.index('data-catalogue-description'), datos, b['id'])
            self.assertLess(datos, html.index('</article>'), b['id'])
            self.assertIn('<dt>ISBN-13</dt><dd>' + b['isbn13'] + '</dd>', html[datos:], b['id'])
            self.assertNotIn('Más datos de la edición', html, b['id'])

    def test_para_quien_goes_between_buy_and_formats_and_only_once(self):
        led = [b for b in self.books if builder.amazon_prices(b) and builder.own_lead(b, self.data)]
        self.assertTrue(led)
        for b in led[:20]:
            html = builder.render_book(self.data, b, self.template)
            lead = html.index('catalogue-own-lead')
            buy, formats = html.index('catalogue-buy-link'), html.index('catalogue-formats', lead)
            self.assertLess(buy, lead, f'{b["id"]}: el botón de compra sigue primero (D2)')
            self.assertLess(lead, formats, f'{b["id"]}: «Para quién es» antes de «Formatos y precios»')
            self.assertEqual(html.count('>Para quién es</h'), 1, f'{b["id"]}: «Para quién es» no se repite abajo')
            self.assertEqual(html.count('catalogue-synopsis-heading'), 1, b['id'])

    def test_genre_filter_ends_with_unknown_and_every_book_has_a_genre_value(self):
        group = re.search(r'data-facet-group="genero".*?</details>', self.hub, re.S).group(0)
        ids = re.findall(r'value="([^"]+)" data-facet="genero"', group)
        self.assertEqual(ids[-1], 'sin-genero', '«Sin género indicado» va el último')
        genres = {c['id'] for c in self.data['categorias'] if c['tipo'] == 'genero'} | {'sin-genero'}
        for found in re.findall(r'data-categories="([^"]*)"', self.hub):
            self.assertTrue(genres & set(found.split()), 'ficha sin ningún valor de género: ' + found)

    def test_age_filter_lists_adults_juvenile_then_ages_from_youngest(self):
        group = re.search(r'data-facet-group="edad".*?</details>', self.hub, re.S).group(0)
        ids = re.findall(r'value="([^"]+)" data-facet="edad"', group)
        self.assertNotIn('sin-edad', ids, '«Sin edad indicada» ya no se ofrece (David, 10/12)')
        named = [i for i in ('adultos', 'juvenil', 'edad-infantil') if i in ids]
        self.assertEqual(ids[:len(named)], named)
        ages = [[int(n) for n in re.findall(r'\d+', i)] for i in ids[len(named):]]
        self.assertEqual(ages, sorted(ages, key=lambda a: (a[0], a[-1] if len(a) > 1 else 99)))
        order = [builder.age_order({'id': i}) for i in ('edad-a-partir-de-9-anos', 'adultos', 'edad-a-partir-de-4-anos', 'juvenil', 'edad-de-0-a-3-anos')]
        self.assertEqual(sorted(order), [builder.age_order({'id': i}) for i in ('adultos', 'juvenil', 'edad-de-0-a-3-anos', 'edad-a-partir-de-4-anos', 'edad-a-partir-de-9-anos')])

    def test_every_card_has_an_age_band(self):
        """Ningún libro sin franja de edad (David, 10/12: «si queda uno, es un fallo»); nombra los que falten."""
        bands = {c['id'] for c in self.data['categorias'] if c['tipo'] == 'edad'} | {builder.AGE_CHILDREN['id']}
        missing = [book for book, found in re.findall(r'data-book-id="([^"]+)" data-categories="([^"]*)"', self.hub)
                   if not bands & set(found.split())]
        self.assertEqual(missing, [], 'libros sin franja de edad: ' + ', '.join(missing[:20]))

    def test_age_band_by_class_when_no_age_is_declared(self):
        def cat(*ids):
            return [{'tipo': 'genero', 'id': i} for i in ids]

        def band(cats, book=None):
            return builder.age_band(cats, book)['id']
        age = {'tipo': 'edad', 'id': 'edad-de-6-a-8-anos'}
        self.assertEqual(band(cat('ensayo')), 'adultos')
        self.assertEqual(band(cat('cocina')), 'adultos')
        self.assertEqual(band(cat('fantasia-juvenil')), 'juvenil')
        self.assertEqual(band(cat('infantil')), 'edad-infantil')
        self.assertEqual(band(cat('narrativa'), {'publico_amazon': 'infantil'}), 'edad-infantil')
        self.assertEqual(band(cat('narrativa'), {'edad_recomendada': 'A partir de 16 años'}), 'juvenil')
        self.assertEqual(band(cat('infantil') + [age]), 'edad-infantil')
        self.assertEqual(band(cat('infantil') + [{'tipo': 'edad', 'id': 'adultos'}]), 'adultos', 'la edad declarada manda')
        shown = [c['id'] for c in builder.facet_categories(cat('infantil') + [age])]
        self.assertIn('edad-de-6-a-8-anos', shown)
        self.assertIn('edad-infantil', shown, 'la franja madre se suma a la exacta')

    def test_price_sort_and_filter_are_per_format(self):
        sort = re.search(r'<select name="orden".*?</select>', self.hub, re.S).group(0)
        self.assertNotIn('precio_asc', sort)
        for key, label in builder.FORMATS.items():
            self.assertIn(f'value="precio_{key}">{label} · del más barato al más caro', sort)
        self.assertIn('data-filter="precio_formato"', self.hub)
        # Un solo recorrido del HTML. Buscar cada libro con una regex sobre el hub entero era cuadrático
        # (libros × tamaño del hub) y tardaba 18,5 min en CI el 02/12.
        cards = {}
        for m in re.finditer(r'data-book-id="([^"]+)"[^>]*', self.hub):
            cards.setdefault(m.group(1), m.group(0))
        for b in self.books:
            expected = ' '.join(f"{o['formato']}:{o['precio_centimos']}" for o in builder.amazon_prices(b))
            self.assertIn(b['id'], cards)
            card = cards[b['id']]
            actual = re.search(r'data-format-prices="([^"]*)"', card)
            self.assertEqual(actual.group(1) if actual else '', expected, b['id'])


if __name__ == "__main__":
    unittest.main()


class CatalogueDealsAndFilters(unittest.TestCase):
    def test_deals_feed_and_card_discounts(self):
        option = {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/B000000001?tag=x', 'fuente_url': 'https://www.amazon.es/dp/B000000001',
                  'fecha_verificacion': '2026-11-04', 'precio_centimos': 1329, 'precio_referencia_centimos': 1899}
        book = {'id': 'lib-1', 'slug': 'libro', 'titulo': 'Libro', 'autores': ['A'], 'portada_local': '/assets/reading-covers/x.webp',
                'fecha_actualizacion': '2026-11-05', 'formatos_compra': [option]}
        self.assertEqual(builder.format_discounts(book, '2026-11-05'), 'tapa-blanda:30:2026-11-04')
        # Audible: el -30 % es el precio de socio, no una oferta (2026-11-05: colaba libros en «25 % o más»).
        audible = {**book, 'formatos_compra': [{**option, 'formato': 'audiolibro'}]}
        self.assertEqual(builder.format_discounts(audible, '2026-11-05'), '')
        deals = json.loads(builder.render_deals([book]))['ofertas']
        self.assertEqual([(d['descuento_pct'], d['tipo'], d['precio_antes_centimos']) for d in deals], [(30, 'descuento', 1899)])
        # Red percentage next to the price, with the check date the browser uses to expire it.
        box = builder.format_box(book, compact=True, anchor='2026-11-05')
        self.assertIn('13,29 € <em class="catalogue-format__off" data-offer-checked="2026-11-04">-30 %</em>', box)
        # Expired check: no badge, no filter entry, no deal.
        self.assertEqual(builder.format_discounts(book, '2026-11-09'), '')
        self.assertNotIn('catalogue-format__off', builder.format_box(book, anchor='2026-11-09'))
        book['fecha_actualizacion'] = '2026-11-09'
        self.assertEqual(json.loads(builder.render_deals([book]))['ofertas'], [])
        # A drop against an earlier price of ours is not an offer.
        book['formatos_compra'] = [{k: v for k, v in option.items() if k != 'precio_referencia_centimos'} | {'precio_anterior_centimos': 2000}]
        self.assertEqual(builder.format_discounts(book), '')

    def test_reconfirmed_offer_does_not_rewrite_html(self):
        """Reconfirmar la misma oferta otro día no cambia la ficha: la fecha del barrido va en ofertas-estado.json."""
        option = {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/B000000001?tag=x', 'fuente_url': 'https://www.amazon.es/dp/B000000001',
                  'fecha_verificacion': '2026-11-04', 'precio_centimos': 1329, 'precio_referencia_centimos': 1899}
        late = {**option, 'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/B000000002?tag=x', 'fuente_url': 'https://www.amazon.es/dp/B000000002'}
        book = {'id': 'lib-1', 'slug': 'libro', 'titulo': 'Libro', 'autores': ['A'], 'portada_local': '/assets/reading-covers/x.webp',
                'fecha_actualizacion': '2026-11-05', 'formatos_compra': [option, late]}
        saved = builder.OFFERS_SWEEP
        self.addCleanup(setattr, builder, 'OFFERS_SWEEP', saved)

        def render(day, late_day):
            book['formatos_compra'] = [{**option, 'fecha_verificacion': day}, {**late, 'fecha_verificacion': late_day}]
            builder.OFFERS_SWEEP = builder.offers_sweep([book])
            return builder.format_box(book, anchor=day), builder.format_discounts(book, day)

        box, discounts = render('2026-11-04', '2026-11-03')
        self.assertEqual(builder.OFFERS_SWEEP, '2026-11-04')
        # La reconfirmada en el último barrido va sin fecha; la que se quedó atrás conserva la suya para caducar.
        self.assertIn('<em class="catalogue-format__off">-30 %</em>', box)
        self.assertIn('data-offer-checked="2026-11-03"', box)
        self.assertEqual(discounts, 'tapa-blanda:30 tapa-dura:30:2026-11-03')
        self.assertEqual(render('2026-11-05', '2026-11-03'), (box, discounts))

    def test_published_cards_show_every_current_discount(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        books = [b for b in data['libros'] if b['estado'] == 'publicado']
        anchor = builder.data_anchor(books)
        pages = [ROOT / 'recomendaciones/index.html', *sorted((ROOT / 'recomendaciones/pagina').glob('*/index.html'))]
        html = ''.join(p.read_text(encoding='utf-8') for p in pages)
        # D9 (10/12): la tarjeta enseña solo el precio del formato al que lleva su enlace; el resto, en la ficha.
        expected = sum(1 for b in books if (o := builder.main_offer(b, anchor)) and o.get('fecha_verificacion')
                       and builder.price_discount(b, o, anchor))
        self.assertGreater(expected, 0)
        self.assertEqual(html.count('class="catalogue-format__off"'), expected)

    def test_only_reliable_filters_and_no_scores_are_public(self):
        # David 2026-11-08: «Día de la Madre» mostraba cualquier libro de crianza. Temática, temporada, contenido
        # y época son reglas propias sobre palabras clave: ni etiqueta, ni filtro, ni texto. Y la Creators API
        # no da valoraciones: ni caja en la tarjeta, ni filtro, ni orden por nota.
        pages = [ROOT / 'recomendaciones/index.html', *sorted((ROOT / 'recomendaciones/pagina').glob('*/index.html'))]
        hub = ''.join(p.read_text(encoding='utf-8') for p in pages)
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        kinds = {c['id']: c['tipo'] for c in data['categorias']}
        # Franjas de edad que pone el constructor aunque los datos no las declaren (todo libro lleva una).
        kinds.update({c['id']: c['tipo'] for c in (builder.AGE_ADULTS, builder.AGE_YOUTH, builder.AGE_CHILDREN)})
        for hidden in ('temporada', 'tematica', 'contenido', 'epoca'):
            self.assertNotIn(f'data-facet="{hidden}"', hub)
            self.assertNotIn(f'data-facet-group="{hidden}"', hub)
        self.assertNotIn('data-filter="valoracion"', hub)
        self.assertNotIn('valoracion_desc', hub)
        self.assertNotIn('data-rating-book', hub)
        self.assertNotIn(builder.DEALS_SEASON, hub)
        shown = {c for found in re.findall(r'data-categories="([^"]*)"', hub) for c in found.split()}
        self.assertTrue(shown)
        # D5: las emociones publicadas también filtran (prefijo propio), pero solo las de config/reading-moods.json.
        moods = json.loads((ROOT / 'config/reading-moods.json').read_text(encoding='utf-8'))['emociones']
        mood_ids = {'emocion-' + k for k in moods}
        self.assertEqual({kinds.get(c) for c in shown if c not in ('sin-edad', 'sin-genero') and c not in mood_ids} - {'genero', 'edad'}, set(), 'data-categories solo con género, edad y emociones')
        script = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        # Libros y autores comparten motor: las facetas conocidas son fijas y el resto sale del HTML de cada página.
        self.assertIn("const KNOWN_FACETS = ['grupo', 'genero', 'edad', 'formato']", script)
        for key in ('temporada', 'tematica', 'valoracion'):
            self.assertNotIn("{key: '" + key + "'", script)

    def test_public_categories_and_tags_keep_only_genre_and_age(self):
        cats = [{'id': 'fantasia', 'nombre': 'Fantasía', 'tipo': 'genero'}, {'id': 'adultos', 'nombre': 'Adultos', 'tipo': 'edad'},
                {'id': 'dia-de-la-madre', 'nombre': 'Día de la Madre', 'tipo': 'temporada'},
                {'id': 'familia-y-crianza', 'nombre': 'Familia', 'tipo': 'tematica'}, {'id': 'clasicos', 'nombre': 'Clásicos', 'tipo': 'epoca'}]
        self.assertEqual([c['id'] for c in builder.public(cats)], ['fantasia', 'adultos'])
        html = builder.tags(cats)
        self.assertIn('Fantasía', html)
        self.assertNotIn('Día de la Madre', html)
        self.assertNotIn('Familia', html)

    def test_discount_rounds_like_amazon_and_ignores_kindle_print_price(self):
        # 2026-11-04: «-4 %» where Amazon shows the legal 5 %, and ebooks at «-50 %» against the print price.
        paper = {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/8400000001?tag=x', 'fuente_url': 'https://www.amazon.es/dp/8400000001',
                 'fecha_verificacion': '2026-11-04', 'precio_centimos': 2081, 'precio_referencia_centimos': 2190}
        ebook = {'formato': 'ebook', 'url': 'https://www.amazon.es/dp/B000000001?tag=x', 'fuente_url': 'https://www.amazon.es/dp/B000000001',
                 'fecha_verificacion': '2026-11-04', 'precio_centimos': 1139, 'precio_referencia_centimos': 2190}
        book = {'id': 'lib-1', 'slug': 'libro', 'titulo': 'Libro', 'autores': ['A'], 'portada_local': '/assets/reading-covers/x.webp',
                'pvp_centimos': 2190, 'formatos_compra': [paper, ebook]}
        self.assertEqual(builder.format_discounts(book), 'tapa-dura:5:2026-11-04')
        self.assertEqual([d['formato'] for d in json.loads(builder.render_deals([book]))['ofertas']], ['tapa-dura'])
        ebook['precio_referencia_centimos'] = 1199  # real Kindle list price
        self.assertEqual(builder.format_discounts(book), 'tapa-dura:5:2026-11-04 ebook:5:2026-11-04')
        ebook['precio_referencia_centimos'] = 1990  # print price of another edition (El portero, 2026-11-05)
        self.assertEqual(builder.format_discounts(book), 'tapa-dura:5:2026-11-04')

    def test_filters_drop_epoch_and_unknown_pages(self):
        html = (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
        self.assertNotIn('data-facet-group="epoca"', html)
        self.assertNotIn('Páginas sin confirmar', html)
        self.assertIn('data-filter="estado"', html)
        # Sin valoraciones fuera de la ficha (David, 08/11): ni «Menos de 3 estrellas» ni «5 estrellas».
        self.assertNotIn('value="menos-3"', html)
        self.assertNotIn('estrellas</option>', html)
        self.assertIn('value="5">5 % o más', html)
