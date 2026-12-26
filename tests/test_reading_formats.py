"""Caja de formatos de Amazon, enlace en español y calendario de lanzamientos con enlace de compra."""
import importlib.util
import json
import re
import unittest
from urllib.parse import parse_qs, urlparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_formats', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

URL = 'https://www.amazon.es/dp/B0TEST1234?tag=davidporto-21'
BOOK = {'id': 'lib-1', 'titulo': 'El volumen del tiempo', 'autores': ['Solvej Balle'], 'editorial': 'Anagrama',
        'fecha_publicacion': '2999-01-01', 'fecha_actualizacion': '2026-11-01', 'slug': 'el-volumen-del-tiempo',
        'formato_edicion': 'tapa-blanda',
        'formatos_compra': [{'formato': 'ebook', 'url': URL, 'precio_centimos': 1044},
                            {'formato': 'tapa-blanda', 'url': URL.replace('B0TEST1234', '8433929000')}]}


class FormatBoxTest(unittest.TestCase):
    def test_trial_buttons_follow_the_purchase_button(self):
        # Libro real de la carga sin ebook: render de ficha completa sin requerir todas las portadas del checkout.
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        original = next(b for b in data['libros'] if b['estado'] == 'publicado'
                        and not any(f.get('formato') == 'ebook' for f in b.get('formatos_compra', [])))
        book = {**original, 'formatos_compra': [*original.get('formatos_compra', []), {
            'formato': 'ebook', 'url': URL, 'precio_centimos': 999}]}
        template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        # Solo este libro: con el catálogo entero, una ficha suelta repartía los afines de 26.000 (10 min).
        html = m.render_book({**data, 'libros': [book]}, book, template)
        formats = html.index('<section class="catalogue-formats"')
        trial = html.index('data-gc="kindle-unlimited-prueba-ficha"')
        # Precios, botón de compra y, después, los dos botones de prueba (David, 26/12).
        self.assertLess(formats, html.index('class="catalogue-buy-link"'))
        self.assertLess(html.index('class="catalogue-buy-link"'), trial)
        self.assertEqual(html.count('class="bk-pruebas"'), 1)
        self.assertEqual(html.count('data-gc="kindle-unlimited-prueba-ficha"'), 1)
        self.assertIn('se renueva de pago', html[trial:trial + 400])

    def test_audible_trial_only_with_a_checked_audiobook(self):
        self.assertNotIn('audible-prueba-ficha', m.format_box(BOOK))
        audio = {**BOOK, 'formatos_compra': BOOK['formatos_compra'] + [
            {'formato': 'audiolibro', 'url': URL.replace('B0TEST1234', 'B0AUDIO123'), 'precio_centimos': 1999}]}
        box = m.format_box(audio)
        # 20/12 (máximo bonus): el botón de Audible es la prueba de ese título; su casilla, con precio, la compra (26/12).
        self.assertIn('data-gc="audible-prueba-casilla-ficha"', box)
        self.assertIn('<span>Audiolibro</span> <strong>19,99 €</strong>', box)
        self.assertIn('Escúchalo con la prueba gratis', box)
        self.assertIn('href="https://www.amazon.es/dp/B0AUDIO123?tag=davidporto-21', box)
        # 20/12: plantilla oficial por audiolibro (mfpdp/<ASIN>), el alta desde ese libro cobra el bonus.
        self.assertIn('href="https://www.amazon.es/hz/audible/mlp/mfpdp/B0AUDIO123?actionCode=AMSTM1450129210001&amp;tag=davidporto-21"', box)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', box)
        card = m.format_box(audio, compact=True)
        self.assertIn('data-gc="audible-prueba-casilla-tarjeta"', card)
        self.assertIn('>Prueba Audible<', card)
        self.assertNotIn('bk-pruebas', card)
        no_price = {**BOOK, 'formatos_compra': BOOK['formatos_compra'] + [
            {'formato': 'audiolibro', 'url': URL.replace('B0TEST1234', 'B0AUDIO123')}]}
        # Sin precio comprobado: no se ofrece la prueba del título (mfpdp), sino la genérica, igual que en la tarjeta.
        self.assertNotIn('audible-prueba-casilla-ficha', m.format_box(no_price))
        self.assertNotIn('mfpdp', m.format_box(no_price))
        self.assertIn('data-gc="audible-prueba-casilla-sin-formato-ficha"', m.format_box(no_price))

    def test_kindle_unlimited_trial_only_with_a_checked_kindle_and_notice(self):
        box = m.format_box(BOOK)
        self.assertIn('href="https://www.amazon.es/kindle-dbs/hz/signup?tag=davidporto-21"', box)
        self.assertIn('data-gc="kindle-unlimited-prueba-ficha"', box)
        self.assertIn('<strong>Kindle Unlimited</strong> Prueba gratis', box)
        self.assertIn('se renueva de pago', box)
        self.assertNotIn('Enlaces de afiliado', box)  # David, 26/12: sin esa frase bajo los botones
        self.assertNotIn('kindle-unlimited-prueba-ficha', m.format_box(BOOK, compact=True))
        no_kindle = {**BOOK, 'formatos_compra': [o for o in BOOK['formatos_compra'] if o['formato'] != 'ebook']}
        self.assertNotIn('data-gc="kindle-unlimited-prueba-ficha"', m.format_box(no_kindle))
        self.assertIn('data-gc="kindle-unlimited-prueba-casilla-sin-formato-ficha"', m.format_box(no_kindle))
        both = m.format_box({**BOOK, 'formatos_compra': BOOK['formatos_compra'] + [
            {'formato': 'audiolibro', 'url': URL.replace('B0TEST1234', 'B0AUDIO123'), 'precio_centimos': 1999}]})
        # Tres formatos y las dos pruebas: todos con el tag.
        self.assertEqual(both.count('rel="sponsored nofollow noopener noreferrer"'), 5)
        self.assertEqual(both.count('tag=davidporto-21'), 5)

    def test_formats_keep_their_order_and_missing_digital_ones_are_left_to_the_trial_buttons(self):
        # Solo casillas de formatos que se compran; Kindle Unlimited y Audible tienen su botón debajo (David, 26/12).
        box = m.format_box(BOOK)
        self.assertNotIn('data-missing-format="tapa-dura"', box)
        self.assertEqual(re.findall(r'data-purchase-format="([^"]+)"', box), ['tapa-blanda', 'ebook'])
        self.assertNotIn('data-trial-format', box)
        self.assertIn('<span>Kindle</span> <strong>10,44 €</strong>', box)
        self.assertIn('<span>Tapa blanda</span> <strong>Ver precio</strong>', box)
        # El nombre accesible empieza por el texto visible (Lighthouse «label-in-name»): sin aria-label que lo tape.
        self.assertNotIn('aria-label="Tapa', box)
        self.assertNotIn('aria-label="Kindle', box)
        self.assertNotIn('✕', box)
        self.assertNotIn('amazon.es/s?', box)
        # 2 formatos + prueba Kindle Unlimited (línea) + prueba Audible (casilla del audiolibro que falta)
        self.assertEqual(box.count('rel="sponsored nofollow noopener noreferrer"'), 4)
        self.assertIn('<h2>Formatos y precios</h2>', box)
        card = m.format_box(BOOK, compact=True)
        self.assertIn('catalogue-formats--card', card)
        self.assertNotIn('<h2>', card)

    def test_main_button_names_and_highlights_the_format_it_buys(self):
        self.assertEqual(m.primary_format(BOOK), 'tapa-blanda')
        box = m.format_box(BOOK)
        self.assertEqual(box.count('is-primary'), 1)
        self.assertIn('catalogue-format is-primary" data-purchase-format="tapa-blanda"', box)
        self.assertNotIn('is-primary', m.format_box(BOOK, compact=True))
        search = {**BOOK, 'formatos_compra': [], 'formato_edicion': None, 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788433929000&tag=davidporto-21'}
        self.assertIsNone(m.primary_format(search))
        self.assertNotIn('is-primary', m.format_box(search))

    def test_cover_buy_button_and_format_share_one_link_after_price_sweep(self):
        # The sweep rewrites the format URL with Amazon's detailPageURL; the book-level link keeps the old one.
        swept = URL.replace('B0TEST1234', '8433929000') + '&linkCode=ogi&th=1&psc=1'
        book = dict(BOOK, url_amazon_afiliada=URL.replace('B0TEST1234', '8433929000'),
                    formatos_compra=[BOOK['formatos_compra'][0], {'formato': 'tapa-blanda', 'url': swept}])
        self.assertEqual(m.amazon_destination(book), m.amazon_es(swept))
        self.assertEqual(m.primary_format(book), 'tapa-blanda')

    def test_published_book_buys_a_format_amazon_sells_not_the_unpriced_edition(self):
        # 21/12, David: la tapa dura de la edición solo la vendían terceros («1 opción a partir de…», sin precio de
        # Amazon) y «Comprar en Amazon» llevaba a ella mientras la tarjeta enseñaba la tapa blanda con precio.
        hard = URL.replace('B0TEST1234', '8427248423')
        soft = URL.replace('B0TEST1234', '8427248431')
        book = dict(BOOK, fecha_publicacion='2026-03-20', formato_edicion='tapa-dura', url_amazon_afiliada=hard,
                    formatos_compra=[{'formato': 'tapa-dura', 'url': hard},
                                     {'formato': 'tapa-blanda', 'url': soft, 'precio_centimos': 1990},
                                     {'formato': 'ebook', 'url': URL, 'precio_centimos': 949}])
        self.assertEqual(m.amazon_destination(book), m.amazon_es(soft))
        self.assertEqual(m.primary_format(book), 'tapa-blanda')
        # Solo el Kindle con precio: va al Kindle, no a la búsqueda del ISBN de la tapa dura.
        only_kindle = dict(book, formatos_compra=[book['formatos_compra'][0], book['formatos_compra'][2]])
        self.assertEqual(m.primary_format(only_kindle), 'ebook')
        # En preventa el formato de la edición sin precio sigue siendo el destino (se reserva antes de tener precio).
        self.assertEqual(m.primary_format(dict(book, fecha_publicacion='2999-01-01')), 'tapa-dura')
        # Sin ningún precio, como antes: la edición.
        unpriced = dict(book, formatos_compra=[{k: v for k, v in o.items() if k != 'precio_centimos'} for o in book['formatos_compra']])
        self.assertEqual(m.primary_format(unpriced), 'tapa-dura')

    def test_book_without_amazon_formats_never_claims_they_do_not_exist(self):
        self.assertNotIn('is-missing', m.format_box({**BOOK, 'formatos_compra': []}))
        # «¡Ya es Navidad!»: tapa dura sin precio barrido. Su formato existe (es el ISBN); Kindle y audiolibro ofrecen
        # la prueba del servicio y la otra tapa no ocupa hueco: la ficha ya no lleva a búsquedas genéricas (20/12).
        book = {**BOOK, 'formatos_compra': [], 'formato_edicion': 'tapa-dura',
                'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788410318557&tag=davidporto-21'}
        box = m.format_box(book)
        self.assertNotIn('✕', box)
        self.assertNotIn('no disponible', box)
        self.assertIn('data-purchase-format="tapa-dura" href="https://www.amazon.es/s?k=9788410318557&amp;tag=davidporto-21', box)
        self.assertNotIn('is-missing', box)
        self.assertNotIn('i=digital-text', box)
        self.assertIn('data-gc="kindle-unlimited-prueba-casilla-sin-formato-ficha"', box)
        self.assertIn('data-gc="audible-prueba-casilla-sin-formato-ficha"', box)
        self.assertEqual(m.primary_format(book), 'tapa-dura')

    def test_sibling_format_without_price_is_searched_not_linked(self):
        # 08/11: formatos añadidos desde la ficha de Amazon sin precio (agotados u otra edición) salían como «Ver
        # precio» con enlace a otra edición. Sin precio y sin ser el formato propio, la casilla busca en su sección.
        book = {**BOOK, 'formato_edicion': 'ebook', 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788433929000&tag=davidporto-21'}
        self.assertEqual([o['formato'] for o in m.purchase_formats(book)], ['ebook'])
        box = m.format_box(book)
        self.assertNotIn('Ver precio', box)
        self.assertNotIn('8433929000?', box)
        self.assertNotIn('data-purchase-format="tapa-blanda"', box)
        self.assertEqual(m.primary_format(book), 'ebook')
        # El formato propio sin precio sí se enlaza: su ISBN es esta edición.
        self.assertIn('<strong>Ver precio</strong>', m.format_box(BOOK))

    def test_card_and_detail_offer_the_same_trial_for_missing_digital_formats(self):
        # 20/12 (David): la ficha llevaba Kindle, audiolibro y tapa sin precio a una búsqueda genérica de Amazon por
        # título, mientras la tarjeta ofrecía la prueba gratis. Ahora las dos hacen lo mismo con la misma función.
        book = {**BOOK, 'formatos_compra': [], 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788433929000&tag=davidporto-21'}
        for compact, where in ((True, 'tarjeta'), (False, 'casilla-sin-formato-ficha')):
            box = m.format_box(book, compact=compact)
            self.assertNotIn('<strong>Buscar</strong>', box)
            self.assertNotIn('data-missing-format', box)
            self.assertNotRegex(box, r'amazon\.es/s\?k=[^"]*&amp;i=')  # ninguna búsqueda por sección
            enlaces = {gc: href for href, gc in re.findall(r'href="([^"]+)"[^>]*data-gc="([^"]+)"', box)}
            enlaces.update({gc: href for gc, href in re.findall(r'data-gc="([^"]+)"[^>]*href="([^"]+)"', box)})
            self.assertEqual(enlaces['kindle-unlimited-prueba-' + where], 'https://www.amazon.es/kindle-dbs/hz/signup?tag=davidporto-21')
            self.assertTrue(enlaces['audible-prueba-' + where].endswith('actionCode=AMSTM1450129210001&amp;tag=davidporto-21'))
            self.assertEqual(box.count('Prueba gratis'), 2)
        # Sin etiqueta de afiliado no se ofrece nada (ni prueba ni búsqueda).
        self.assertNotIn('bk-pruebas', m.format_box({**BOOK, 'formatos_compra': [], 'amazon_busqueda_isbn': None}))

    def test_card_paper_prices_share_one_line_with_a_dash_when_one_is_missing(self):
        # 20/12 (David): tapa dura y blanda, una fila cada una como Kindle y Audiolibro (antes, dos columnas con hueco).
        both = {**BOOK, 'formatos_compra': [
            {**BOOK['formatos_compra'][0], 'formato': 'tapa-dura', 'precio_centimos': 2000},
            {**BOOK['formatos_compra'][0], 'formato': 'tapa-blanda', 'precio_centimos': 1200}]}
        box = m.format_box(both, compact=True)
        self.assertNotIn('catalogue-format-pair', box)
        self.assertRegex(box, r'<li data-cell-format="tapa-dura"><a [^>]*data-purchase-format="tapa-dura"[^>]*><span>Tapa dura</span> <strong>20,00 €</strong>.*</li><li data-cell-format="tapa-blanda"><a [^>]*><span>Tapa blanda</span> <strong>12,00 €</strong>')
        only_soft = {**both, 'formatos_compra': both['formatos_compra'][1:], 'formato_edicion': None, 'amazon_busqueda_isbn': None}
        box = m.format_box(only_soft, compact=True)
        # 15/12 (David): con una sola tapa, fila normal (etiqueta a la izquierda, precio a la derecha), sin guion.
        self.assertNotIn('catalogue-format-pair', box)
        self.assertNotIn('—', box)
        self.assertIn('<span>Tapa blanda</span> <strong>', box)
        self.assertIn('data-purchase-format="tapa-blanda"', box)
        no_paper = {**both, 'formatos_compra': [], 'formato_edicion': None, 'amazon_busqueda_isbn': None}
        self.assertNotIn('catalogue-format-pair', m.format_box(no_paper, compact=True))
        # La ficha (no compacta) sigue con las cuatro casillas.
        self.assertNotIn('catalogue-format-pair', m.format_box(both))

    def test_card_offers_kindle_unlimited_and_audible_trials_when_the_book_lacks_them(self):
        # 15/12 (David): Kindle y Audible no desaparecen de la tarjeta; sin precio, prueba gratis con la etiqueta del libro.
        card = m.format_box(BOOK, compact=True)  # BOOK tiene Kindle con precio y no tiene audiolibro
        self.assertIn('<span>Kindle</span> <strong>10,44 €</strong>', card)
        self.assertNotIn('data-trial-format="ebook"', card)
        self.assertRegex(card, r'data-trial-format="audiolibro"[^>]*href="https://www\.amazon\.es/hz/audible/[^"]*&amp;tag=davidporto-21"')
        self.assertIn('<span>Audible</span> <strong>Prueba gratis</strong>', card)
        no_kindle = {**BOOK, 'formatos_compra': [o for o in BOOK['formatos_compra'] if o['formato'] != 'ebook']}
        self.assertRegex(m.format_box(no_kindle, compact=True), r'data-trial-format="ebook"[^>]*href="https://www\.amazon\.es/kindle-dbs/hz/signup\?tag=davidporto-21"')
        untagged = {**no_kindle, 'formatos_compra': [], 'formato_edicion': None, 'amazon_busqueda_isbn': None, 'url_amazon_afiliada': None}
        self.assertNotIn('data-trial-format', m.format_box(untagged, compact=True))
        # 20/12 (David): la ficha hace lo mismo que la tarjeta, nada de búsquedas genéricas en Amazon.
        self.assertIn('data-gc="kindle-unlimited-prueba-casilla-sin-formato-ficha"', m.format_box(no_kindle))
        self.assertNotIn('amazon.es/s?', m.format_box(no_kindle))

    def test_trial_links_always_carry_the_affiliate_tag_and_the_official_shape(self):
        # 15/12 (David): una prueba gratis sin tag no acredita la recompensa; Audible usa la URL de la tabla oficial.
        self.assertIn('/hz/audible/mlp/mdp/discovery?actionCode=AMSTM1450129210001', m.AUDIBLE_TRIAL)
        self.assertIn('/hz/audible/mlp/mfpdp/{asin}?actionCode=AMSTM1450129210001', m.AUDIBLE_TITLE_TRIAL)
        # 20/12: la página de la promoción de Afiliados da signup; el alta por otra página no cobra.
        self.assertEqual(m.KINDLE_UNLIMITED_TRIAL, 'https://www.amazon.es/kindle-dbs/hz/signup')
        no_kindle = {**BOOK, 'formatos_compra': [o for o in BOOK['formatos_compra'] if o['formato'] != 'ebook']}
        both = {**BOOK, 'formatos_compra': BOOK['formatos_compra'] + [{**BOOK['formatos_compra'][0], 'formato': 'audiolibro', 'precio_centimos': 900}]}
        for html in (m.format_box(BOOK, compact=True), m.format_box(no_kindle, compact=True), m.format_box(both)):
            hrefs = re.findall(r'href="([^"]*(?:kindle-dbs/hz/signup|audible/mlp)[^"]*)"', html)
            self.assertTrue(hrefs)
            for href in hrefs:
                self.assertEqual(parse_qs(urlparse(href.replace('&amp;', '&')).query).get('tag'), ['davidporto-21'], href)

    def test_audible_trial_goes_to_the_audiobook_page_and_falls_back_to_the_general_one(self):
        # 20/12: con ASIN, mfpdp/<ASIN> (alta desde ese audiolibro); sin ASIN reconocible, mdp/discovery.
        self.assertEqual(m.audible_trial_url({'url': 'https://www.amazon.es/dp/B0DMPTBTCD?tag=x-21'}, 'davidporto-21'),
                         'https://www.amazon.es/hz/audible/mlp/mfpdp/B0DMPTBTCD?actionCode=AMSTM1450129210001&tag=davidporto-21')
        self.assertEqual(m.audible_trial_url({'url': 'https://www.amazon.es/La-diosa/dp/B0DMPTBTCD/ref=x'}, 'davidporto-21'),
                         'https://www.amazon.es/hz/audible/mlp/mfpdp/B0DMPTBTCD?actionCode=AMSTM1450129210001&tag=davidporto-21')
        for url in ('https://www.amazon.es/s?k=9788400000000', 'https://example.com/dp/B0DMPTBTCD', '', None):
            self.assertEqual(m.audible_trial_url({'url': url}, 'davidporto-21'),
                             m.AUDIBLE_TRIAL + '&tag=davidporto-21', url)

    def test_every_amazon_link_in_every_format_combination_keeps_tag_and_promotion_codes(self):
        # 20/12 (David): todo enlace con davidporto-21; Audible con el actionCode de la promoción (bonus 10/15 €);
        # Kindle Unlimited por su página de alta (3 €); el actionCode nunca en papel ni Kindle; el precio del
        # audiolibro sigue en su /dp (el precio mostrado es el de destino) y la prueba va a mfpdp/<ASIN>.
        import itertools
        asins = {'tapa-dura': '84339290AA', 'tapa-blanda': '8433929000', 'ebook': 'B0TEST1234', 'audiolibro': 'B0AUDIO123'}
        checked = 0
        for present in itertools.product((None, 'sin-precio', 'con-precio'), repeat=4):
            formats = [{'formato': f, 'url': URL.replace('B0TEST1234', asins[f]), **({'precio_centimos': 1500} if state == 'con-precio' else {})}
                       for f, state in zip(asins, present) if state]
            book = {**BOOK, 'formatos_compra': formats, 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788433929000&tag=davidporto-21'}
            for compact in (False, True):
                html = m.format_box(book, compact=compact).replace('&amp;', '&')
                for href in re.findall(r'href="([^"]+)"', html):
                    u = urlparse(href)
                    if u.hostname != 'www.amazon.es':
                        continue
                    checked += 1
                    q = parse_qs(u.query)
                    self.assertEqual(q.get('tag'), ['davidporto-21'], href)
                    if u.path.startswith('/hz/audible/'):
                        self.assertEqual(q.get('actionCode'), ['AMSTM1450129210001'], href)
                        self.assertIn(u.path, ('/hz/audible/mlp/mdp/discovery', '/hz/audible/mlp/mfpdp/B0AUDIO123'), href)
                    else:
                        self.assertNotIn('actionCode', q, href)
                    if u.path.startswith('/kindle-dbs/'):
                        self.assertEqual(u.path, '/kindle-dbs/hz/signup', href)
                audio = dict(zip(asins, present))['audiolibro']
                if audio == 'con-precio':
                    # En la tarjeta la casilla abre la prueba de Audible del título; en la ficha compra y la prueba es su botón.
                    prueba = 'href="https://www.amazon.es/hz/audible/mlp/mfpdp/B0AUDIO123?actionCode=AMSTM1450129210001&tag=davidporto-21"'
                    self.assertIn('data-purchase-format="audiolibro" data-gc="audible-prueba-casilla-tarjeta" ' + prueba if compact else prueba, html)
                    if not compact:
                        self.assertIn('data-purchase-format="audiolibro" href="https://www.amazon.es/dp/B0AUDIO123?tag=davidporto-21', html)
        self.assertGreater(checked, 300)

    def test_card_byline_keeps_the_full_text_in_title(self):
        book = {**BOOK, 'editorial': 'Editorial con un nombre larguísimo', 'numero_paginas': 321}
        self.assertIn('title="Editorial con un nombre larguísimo · 321 páginas"', m.byline(book))

    def test_amazon_links_ask_for_spanish(self):
        self.assertEqual(m.amazon_es(URL), URL + '&language=es_ES')
        self.assertEqual(m.amazon_es('https://www.amazon.es/dp/X'), 'https://www.amazon.es/dp/X?language=es_ES')
        self.assertEqual(m.amazon_es(URL + '&language=es_ES'), URL + '&language=es_ES')
        self.assertEqual(m.amazon_es('https://www.example.com/x'), 'https://www.example.com/x')
        self.assertIsNone(m.amazon_es(None))
        self.assertIn('language=es_ES', m.format_box(BOOK))

    def test_release_calendar_carries_the_tagged_amazon_link(self):
        ics = m.render_release_ics([BOOK]).replace('\r\n ', '')
        self.assertIn('Comprar en Amazon: ' + m.amazon_destination(BOOK), ics)
        self.assertIn('tag=davidporto-21', ics)
        self.assertIn('Ficha: ' + m.SITE + m.url(BOOK), ics)

    def test_real_catalogue_has_no_catch_all_type(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        m.index_categories(data)  # sin el índice recalcula las categorías en cada libro (minutos)
        self.addCleanup(setattr, m, 'CATEGORY_INDEX', None)
        groups = {m.book_group(m.categories(data, b)) for b in data['libros'] if b['estado'] == 'publicado'}
        self.assertNotIn('otros', groups)
        self.assertIn('poesia', groups)
        html = m.render_filters(data, m.group_options(dict.fromkeys(groups, 1)))
        # El cajón: subtítulo «otros» u opción que se llama solo «Otros». Una categoría real de Amazon puede empezar
        # por «Otros» («Otros soportes y técnicas (Arte y fotografía)») y no es un comodín.
        self.assertNotIn('data-section-head="otros"', html)
        self.assertNotRegex(html, r'>Otros<|"Otros"|value="otros"')


if __name__ == '__main__':
    unittest.main()
