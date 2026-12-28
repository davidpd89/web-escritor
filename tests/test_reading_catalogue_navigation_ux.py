"""Usabilidad del catálogo: compra junto a la cabecera, edades ordenadas y precios por formato.

Usa datos y plantillas reales; sin peticiones HTTP.
"""
import importlib.util
import json
import os
import re
import unittest
from unittest import mock
import warnings
from datetime import date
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
        builder.index_categories(cls.data, reparto=False)
        cls.template = (ROOT / "scripts/templates/reading-catalogue.html.tmpl").read_text(encoding="utf-8")
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS.update(builder.load_own_texts(ROOT))
        cls.books = builder.validate(cls.data, ROOT)
        # Sin el índice de main(), cada tarjeta recalcula las categorías activas: 181 páginas × 10 s = 30 min.
        builder.index_categories(cls.data, reparto=False)
        cls.hub = '\n'.join(builder.render_hub_pages(cls.data, cls.books, cls.template))

    def test_amazon_box_follows_the_heading_before_the_orientation_texts(self):
        priced = [b for b in self.books if builder.amazon_prices(b) and builder.own_text_section(b, self.data)]
        self.assertTrue(priced)
        for b in priced[:20]:
            html = builder.render_book(self.data, b, self.template)
            heading_end = html.index('</header>', html.index('catalogue-book-heading'))
            formats, buy = html.index('catalogue-formats', heading_end), html.index('catalogue-buy-link', heading_end)
            self.assertLess(max(formats, buy), html.index('catalogue-own-text'), b['id'])
            self.assertLess(max(formats, buy), html.index('data-catalogue-description'), b['id'])

    def test_genre_filter_ends_with_unknown_and_every_book_has_a_genre_value(self):
        group = re.search(r'data-facet-group="genero".*?</details>', self.hub, re.S).group(0)
        ids = re.findall(r'value="([^"]+)" data-facet="genero"', group)
        # «Sin género indicado» solo se ofrece si algún libro de la vista por defecto lo tiene (un valor con 0 resultados no se ofrece);
        # si se ofrece, va el último.
        self.assertNotIn('sin-genero', ids[:-1], '«Sin género indicado», si está, va el último')
        if 'sin-genero' not in ids:
            self.assertFalse([f for f in re.findall(r'data-categories="([^"]*)"', self.hub) if 'sin-genero' in f.split()],
                             'hay fichas sin género pero el filtro no ofrece «Sin género indicado»')
        genres = {c['id'] for c in self.data['categorias'] if c['tipo'] == 'genero'} | {'sin-genero'}
        for found in re.findall(r'data-categories="([^"]*)"', self.hub):
            self.assertTrue(genres & set(found.split()), 'ficha sin ningún valor de género: ' + found)

    def test_age_filter_is_removed_but_age_metadata_order_stays_available(self):
        self.assertNotIn('data-facet-group="edad"', self.hub)
        order = [builder.age_order({'id': i}) for i in ('edad-a-partir-de-9-anos', 'adultos', 'edad-a-partir-de-4-anos', 'juvenil', 'edad-de-0-a-3-anos')]
        self.assertEqual(sorted(order), [builder.age_order({'id': i}) for i in ('adultos', 'juvenil', 'edad-de-0-a-3-anos', 'edad-a-partir-de-4-anos', 'edad-a-partir-de-9-anos')])

    def test_price_sort_and_filter_are_per_format(self):
        sort = re.search(r'<select name="orden".*?</select>', self.hub, re.S).group(0)
        self.assertNotIn('precio_asc', sort)
        # El bolsillo es formato propio en la casilla pero no tiene orden ni filtro de precio aparte (PRICE_FILTER_FORMATS).
        self.assertLessEqual(set(builder.PRICE_FILTER_FORMATS), set(builder.FORMATS))
        for key in builder.PRICE_FILTER_FORMATS:
            self.assertIn(f'value="precio_{key}">{builder.FORMATS[key]} · del más barato al más caro', sort)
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




class CatalogueDealsAndFilters(unittest.TestCase):
    # Libros sintéticos con fechas fijas: el día del despliegue (CATALOGO_HOY, fijado al importar el builder en la
    # puerta) caducaría sus ofertas; se decide con la fecha de sus propios datos (#2710, 23/12).
    @mock.patch.object(builder, 'HOY', None)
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
        # Los mismos libros que pinta el catálogo (validate) y las mismas ofertas que caben en su tarjeta (card_offers).
        books = builder.validate(data, ROOT)
        # El mismo día con el que se materializaron las páginas (CATALOGO_HOY, que la acción materializar deja en el
        # entorno del job): con solo la fecha de los datos, una puerta tras las 00:00 antes de la carga contaba con el
        # día anterior y 3 ofertas recién caducadas daban 6762 != 6765 (#2689, 23/12).
        anchor = builder.dia_del_despliegue(None, os.environ) or builder.data_anchor(books)
        pages = [ROOT / 'recomendaciones/index.html', *sorted((ROOT / 'recomendaciones/pagina').glob('*/index.html'))]
        html = ''.join(p.read_text(encoding='utf-8') for p in pages)
        expected = sum(1 for b in books for o in builder.card_offers(b)
                       if o.get('fecha_verificacion') and builder.price_discount(b, o, anchor))
        # Contrato: toda ficha con descuento vigente muestra su insignia y ninguna sin descuento vigente la muestra.
        # Con 0 vigentes (barrido de precios de hace más de OFFER_MAX_DAYS días) hay que ver 0 insignias, no fallar:
        # 17/12/2026 este test exigía > 0 y tumbaba todas las PR mientras la carga nocturna no consultaba Amazon.
        self.assertEqual(html.count('class="catalogue-format__off"'), expected)
        # La antigüedad del barrido se vigila aparte y solo avisa (umbrales: conservar, no bloquear).
        sweep = builder.offers_sweep(books)
        try:
            age = (date.fromisoformat(anchor) - date.fromisoformat(sweep)).days
        except ValueError:
            age = 0
        if age > builder.OFFER_MAX_DAYS:
            warnings.warn(f'Barrido de precios de hace {age} días ({sweep}, referencia {anchor}): '
                          f'{expected} descuentos vigentes. Aviso, no fallo.', stacklevel=1)

    def test_only_reliable_filters_and_no_scores_are_public(self):
        # David 2026-11-08: «Día de la Madre» mostraba cualquier libro de crianza. Temática, temporada, contenido
        # y época son reglas propias sobre palabras clave: ni etiqueta, ni filtro, ni texto. Y la Creators API
        # no da valoraciones: ni caja en la tarjeta, ni filtro, ni orden por nota.
        pages = [ROOT / 'recomendaciones/index.html', *sorted((ROOT / 'recomendaciones/pagina').glob('*/index.html'))]
        hub = ''.join(p.read_text(encoding='utf-8') for p in pages)
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        kinds = {c['id']: c['tipo'] for c in data['categorias']}
        for hidden in ('temporada', 'tematica', 'contenido', 'epoca'):
            self.assertNotIn(f'data-facet="{hidden}"', hub)
            self.assertNotIn(f'data-facet-group="{hidden}"', hub)
        self.assertNotIn('data-filter="valoracion"', hub)
        self.assertIn('<option value="valoracion_desc" data-sort-market="ratings" disabled hidden>Mejor valorados</option>', hub)
        self.assertNotIn('data-rating-book', hub)
        self.assertNotIn(builder.DEALS_SEASON, hub)
        shown = {c for found in re.findall(r'data-categories="([^"]*)"', hub) for c in found.split()}
        self.assertTrue(shown)
        # «Ediciones especiales» (David, 22/12) sale de la misma regla que la cinta de la tarjeta, no de palabras clave.
        # «Sagas» (David, 25/12, #3133) es otra casilla propia del panel: sale de orden_sagas, no de palabras clave.
        propias = ('sin-edad', 'sin-genero', builder.SPECIAL_EDITION, *builder.EDITION_KINDS.values(), builder.KINDLE_UNLIMITED, builder.DE_SAGA,
                   *(v for _g, _t, opciones in builder.extras_amazon.GRUPOS for v, _n in opciones),  # película, música, bebés (27/12)
                   *(v for v, _n in builder.idiomas_libro.opciones_filtro(None)))
        self.assertEqual({kinds.get(c) for c in shown if c not in propias} - {'genero', 'edad'}, set(), 'data-categories solo con género y edad')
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

    # Libros sintéticos con fechas fijas: el día del despliegue (CATALOGO_HOY, fijado al importar el builder en la
    # puerta) caducaría sus ofertas; se decide con la fecha de sus propios datos (#2710, 23/12).
    @mock.patch.object(builder, 'HOY', None)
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
        self.assertIn('type="checkbox" name="descuento" value="1"', html)
        self.assertIn('Solo con descuento', html)


if __name__ == "__main__":
    unittest.main()
