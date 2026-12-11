"""Caja de formatos de Amazon, enlace en español y calendario de lanzamientos con enlace de compra."""
import importlib.util
import json
import unittest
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
    def test_audible_trial_only_with_a_checked_audiobook(self):
        self.assertNotIn('audible-prueba-ficha', m.format_box(BOOK))
        audio = {**BOOK, 'formatos_compra': BOOK['formatos_compra'] + [
            {'formato': 'audiolibro', 'url': URL.replace('B0TEST1234', 'B0AUDIO123'), 'precio_centimos': 1999}]}
        box = m.format_box(audio)
        self.assertIn('data-gc="audible-prueba-ficha"', box)
        self.assertIn('membership/plus?actionCode=AMSTM1450129210001&amp;tag=davidporto-21', box)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', box)
        self.assertNotIn('audible-prueba-ficha', m.format_box(audio, compact=True))
        no_price = {**BOOK, 'formatos_compra': BOOK['formatos_compra'] + [
            {'formato': 'audiolibro', 'url': URL.replace('B0TEST1234', 'B0AUDIO123')}]}
        self.assertNotIn('audible-prueba-ficha', m.format_box(no_price))

    def test_checked_formats_first_and_unchecked_ones_never_take_a_box(self):
        # 11/12: con precio, luego ficha sin precio; sin comprobar, ni casilla ni guion en la ficha.
        box = m.format_box(BOOK)
        self.assertLess(box.index('data-purchase-format="ebook"'), box.index('data-purchase-format="tapa-blanda"'))
        self.assertIn('<span>Kindle</span> <strong>10,44 €</strong>', box)
        self.assertIn('<span>Tapa blanda</span> <strong>Ver precio</strong>', box)
        self.assertEqual(box.count('<li>'), 2)
        self.assertNotIn('is-missing', box)
        self.assertNotIn('catalogue-formats__more', box)  # sin ISBN no hay búsqueda: nada que ofrecer
        self.assertEqual(box.count('data-format-link="ficha"'), 2)
        self.assertNotIn('data-format-link="busqueda"', box)
        # El nombre accesible empieza por el texto visible (Lighthouse «label-in-name»): sin aria-label que lo tape.
        self.assertNotIn('aria-label="Tapa', box)
        self.assertNotIn('aria-label="Kindle', box)
        self.assertNotIn('✕', box)
        self.assertEqual(box.count('rel="sponsored nofollow noopener noreferrer"'), 2)
        self.assertIn('<h2>Formatos y precios en Amazon</h2>', box)
        card = m.format_box(BOOK, compact=True)
        self.assertIn('catalogue-formats--card', card)
        self.assertNotIn('<h2>', card)
        # La tarjeta conserva las cuatro casillas (la CSS oculta las no comprobadas), también por prioridad.
        self.assertEqual(card.count('<li>'), 4)
        self.assertLess(card.index('data-purchase-format="tapa-blanda"'), card.index('data-missing-format="tapa-dura"'))

    def test_unchecked_searches_go_to_a_text_line_after_the_priced_boxes(self):
        isbn = 'https://www.amazon.es/s?k=9788433929000&tag=davidporto-21'
        book = {**BOOK, 'amazon_busqueda_isbn': isbn, 'formatos_compra': [
            {'formato': 'tapa-blanda', 'url': URL.replace('B0TEST1234', '8433929000'), 'precio_centimos': 1230},
            {'formato': 'ebook', 'url': URL, 'precio_centimos': 949}]}
        box = m.format_box(book)
        self.assertTrue(box.index('<span>Tapa blanda</span>') < box.index('<span>Kindle</span>') < box.index('catalogue-formats__more'))
        self.assertEqual(box.count('<li>'), 2)
        self.assertNotIn('is-missing', box)
        self.assertIn('Buscar otros formatos en Amazon: <a data-missing-format="tapa-dura"', box)
        self.assertIn('data-missing-format="audiolibro"', box)
        self.assertIn('i=audible', box)
        self.assertEqual(box.count('rel="sponsored nofollow noopener noreferrer"'), 4)
        # Precio antes que búsqueda por ISBN aunque el orden de formatos diga lo contrario.
        own = {**book, 'formato_edicion': 'tapa-dura', 'formatos_compra': book['formatos_compra'][1:]}
        box = m.format_box(own)
        self.assertLess(box.index('data-purchase-format="ebook"'), box.index('data-purchase-format="tapa-dura"'))
        self.assertIn('<strong>Buscar por ISBN</strong>', box)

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

    def test_book_without_amazon_formats_never_claims_they_do_not_exist(self):
        self.assertEqual(m.format_box({**BOOK, 'formatos_compra': []}).count('is-missing'), 4)
        # «¡Ya es Navidad!»: tapa dura sin precio barrido. Su formato existe (es el ISBN) y el resto se busca.
        book = {**BOOK, 'formatos_compra': [], 'formato_edicion': 'tapa-dura',
                'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788410318557&tag=davidporto-21'}
        box = m.format_box(book)
        self.assertNotIn('✕', box)
        self.assertNotIn('no disponible', box)
        # La búsqueda por ISBN es comprobada (esta edición): las demás búsquedas bajan a la línea de texto.
        self.assertIn('data-purchase-format="tapa-dura" data-format-link="busqueda" href="https://www.amazon.es/s?k=9788410318557&amp;tag=davidporto-21', box)
        # 10/12: una búsqueda no se presenta como ficha con precio pendiente.
        self.assertIn('<span>Tapa dura</span> <strong>Buscar por ISBN</strong>', box)
        self.assertNotIn('Ver precio', box)
        self.assertEqual(box.count('data-format-link="busqueda"'), 4)
        self.assertEqual(box.count('is-missing'), 0)
        self.assertEqual(box.count('<li>'), 1)
        self.assertIn('Buscar otros formatos en Amazon:', box)
        self.assertIn('i=digital-text&amp;tag=davidporto-21', box)
        self.assertIn('i=audible', box)
        self.assertEqual(m.primary_format(book), 'tapa-dura')

    def test_sibling_format_without_price_is_searched_not_linked(self):
        # 08/11: formatos añadidos desde la ficha de Amazon sin precio (agotados u otra edición) salían como «Ver
        # precio» con enlace a otra edición. Sin precio y sin ser el formato propio, la casilla busca en su sección.
        book = {**BOOK, 'formato_edicion': 'ebook', 'amazon_busqueda_isbn': 'https://www.amazon.es/s?k=9788433929000&tag=davidporto-21'}
        self.assertEqual([o['formato'] for o in m.purchase_formats(book)], ['ebook'])
        box = m.format_box(book)
        self.assertNotIn('Ver precio', box)
        self.assertNotIn('8433929000?', box)
        self.assertIn('data-missing-format="tapa-blanda"', box)
        self.assertEqual(m.primary_format(book), 'ebook')
        # El formato propio sin precio sí se enlaza: su ISBN es esta edición.
        self.assertIn('<strong>Ver precio</strong>', m.format_box(BOOK))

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
        groups = {m.book_group(m.categories(data, b)) for b in data['libros'] if b['estado'] == 'publicado'}
        self.assertNotIn('otros', groups)
        self.assertIn('poesia', groups)
        self.assertNotIn('Otros', m.render_filters(data, m.group_options(dict.fromkeys(groups, 1))))


if __name__ == '__main__':
    unittest.main()
