"""ASIN de otro libro guardados como formato, la edición de bolsillo como formato propio y los precios desorbitados.

Caso real (21/12): «La madre» enlazaba como Kindle «Mano a mano. Madre esperanza», del mismo autor, con el precio que la
ficha de Amazon daba a su selector; «Veinticuatro horas en la vida de una mujer» enseñaba una tapa dura a 312 €.
Los libros de los tests son sintéticos sobre la ficha de prueba de test_reading_amazon_market."""
import copy
import importlib.util
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
from reading_amazon_market import (apply_audit, discovery_reason, drop_foreign_asins, drop_price_outliers,  # noqa: E402
                                   other_title, select_offers)
from reading_editorial_sources import editorial_excerpt, editorial_synopsis  # noqa: E402
from test_reading_amazon_market import BOOK, kindle, response  # noqa: E402

spec = importlib.util.spec_from_file_location('build_reading_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

NOW = datetime(2026, 12, 21, 3, tzinfo=timezone.utc)
STRAY = 'B0STRAY001'


def book_with_ebook(asin=STRAY):
    return {**copy.deepcopy(BOOK), 'formatos_compra': [
        {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8498382378?tag=davidporto-21'},
        {'formato': 'ebook', 'url': f'https://www.amazon.es/dp/{asin}?tag=davidporto-21'}]}


class OtherTitleTests(unittest.TestCase):
    def test_another_book_by_the_same_author_is_another_title(self):
        self.assertTrue(other_title('MANO A MANO. MADRE ESPERANZA', 'La madre'))

    def test_translation_and_collection_suffixes_are_the_same_book(self):
        self.assertFalse(other_title('La Madre / The Mother', 'La madre'))
        self.assertFalse(other_title('La madre (Histórica)', 'La madre'))
        self.assertFalse(other_title('La madre: una novela (Edición de bolsillo)', 'La madre'))


class ForeignAsinTests(unittest.TestCase):
    def test_stored_ebook_with_another_title_is_reported_and_dropped(self):
        book = book_with_ebook()
        strays = []
        offers = select_offers(book, kindle(title='Mano a mano. Madre esperanza', asin=STRAY), 'davidporto-21', NOW, strays=strays)
        self.assertEqual(offers, [])
        self.assertEqual([(s['asin'], s['formato']) for s in strays], [(STRAY, 'ebook')])
        self.assertEqual(drop_foreign_asins(book, strays), ['ebook'])
        self.assertEqual([o['formato'] for o in book['formatos_compra']], ['tapa-blanda'])
        self.assertEqual(book['asin_ajenos'], [STRAY])

    def test_the_voice_leaves_with_its_recording(self):
        audio = {'formato': 'audiolibro', 'url': f'https://www.amazon.es/dp/{STRAY}?tag=davidporto-21'}
        voz = {'narradores': ['Alyson Krawchuk'], 'duracion_audiolibro_min': 492}
        book = {**copy.deepcopy(BOOK), 'formatos_compra': [audio], **voz}
        self.assertEqual(drop_foreign_asins(book, [{'libro_id': book['id'], 'asin': STRAY}]), ['audiolibro'])
        self.assertFalse(set(voz) & set(book))
        # Si se va el Kindle y el audiolibro se queda, la voz también se queda.
        ebook = {'formato': 'ebook', 'url': f'https://www.amazon.es/dp/{STRAY}'}
        suyo = {'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0GXC55332'}
        book = {**copy.deepcopy(BOOK), 'formatos_compra': [ebook, suyo], **voz}
        self.assertEqual(drop_foreign_asins(book, [{'libro_id': book['id'], 'asin': STRAY}]), ['ebook'])
        self.assertEqual(book['narradores'], ['Alyson Krawchuk'])

    def test_same_book_with_another_subtitle_is_not_a_stray(self):
        strays = []
        select_offers(book_with_ebook(), kindle(title='Coraline (Edición ilustrada)', asin=STRAY), 'davidporto-21', NOW, strays=strays)
        self.assertEqual(strays, [])

    def test_own_isbn10_is_never_a_stray(self):
        payload = response()
        payload['searchResult']['items'][0]['itemInfo']['title'] = {'displayValue': 'Otro libro distinto'}
        payload['searchResult']['items'][0]['itemInfo']['externalIds'] = {}
        strays = []
        select_offers(book_with_ebook(), payload, 'davidporto-21', NOW, strays=strays)
        self.assertEqual(strays, [])

    def test_page_audit_does_not_bring_back_a_foreign_asin(self):
        book = {**copy.deepcopy(BOOK), 'formatos_compra': [], 'asin_ajenos': [STRAY]}
        record = {'estado': 'ok', 'fecha': '2026-12-21', 'amazon': {'tapa-blanda': '8498382378', 'ebook': STRAY}}
        self.assertEqual(apply_audit(book, record, 'davidporto-21'), 1)
        self.assertEqual([o['formato'] for o in book['formatos_compra']], ['tapa-blanda'])


class PocketFormatTests(unittest.TestCase):
    def test_page_audit_adds_pocket_with_its_price(self):
        book = {**copy.deepcopy(BOOK), 'formatos_compra': []}
        record = {'estado': 'ok', 'fecha': '2026-12-21', 'amazon': {'tapa-blanda': '8498382378', 'ebook': 'B00EBOOK01'},
                  'ficha': {'bolsillo': {'asin': '8466300001', 'precio_centimos': 995}, 'precios': {'tapa-blanda': 1895}}}
        self.assertEqual(apply_audit(book, record, 'davidporto-21'), 3)
        by_format = {o['formato']: o for o in book['formatos_compra']}
        self.assertEqual([o['formato'] for o in book['formatos_compra']], ['tapa-blanda', 'bolsillo', 'ebook'])
        self.assertEqual(by_format['bolsillo']['precio_centimos'], 995)
        self.assertEqual(by_format['bolsillo']['url'], 'https://www.amazon.es/dp/8466300001?tag=davidporto-21')

    def test_page_audit_prices_pass_the_data_contract(self):
        # #2689 (22/12): precio de la ficha con fecha posterior a la revisión del libro, y un ebook a precio absurdo.
        from reparar_en_origen import detecta_precios
        book = {**copy.deepcopy(BOOK), 'precios_amazon_revision': '2026-12-18', 'formatos_compra': []}
        record = {'estado': 'ok', 'fecha': '2026-12-21', 'amazon': {'tapa-blanda': '8498382378', 'ebook': 'B00EBOOK01'},
                  'ficha': {'precios': {'tapa-blanda': 1895, 'ebook': 9_999_999}}}
        apply_audit(book, record, 'davidporto-21')
        self.assertIsNone(detecta_precios(book))
        self.assertEqual(book['precios_amazon_revision'], '2026-12-21')
        self.assertNotIn('precio_centimos', {o['formato']: o for o in book['formatos_compra']}['ebook'])

    def test_api_paperback_binding_prices_a_stored_pocket(self):
        book = {**copy.deepcopy(BOOK), 'formatos_compra': [
            {'formato': 'bolsillo', 'url': 'https://www.amazon.es/dp/8498382378?tag=davidporto-21'}]}
        mismatches = []
        offers = select_offers(book, response(), 'davidporto-21', NOW, mismatches=mismatches)
        self.assertEqual(mismatches, [])
        self.assertEqual([(o['formato'], o['precio_centimos']) for o in offers], [('bolsillo', 1135)])

    def test_missing_pocket_does_not_keep_formats_unsearched(self):
        book = {**copy.deepcopy(BOOK), 'formatos_amazon_buscados': '2026-12-20', 'formatos_compra': [
            {'formato': f, 'url': f'https://www.amazon.es/dp/{a}?tag=x'}
            for f, a in (('tapa-blanda', '8498382378'), ('tapa-dura', '8400000001'), ('ebook', 'B00EBOOK01'), ('audiolibro', 'B00AUDIO01'))]}
        self.assertIsNone(discovery_reason(book, NOW))

    def test_card_shows_pocket_row_only_with_price(self):
        book = {**copy.deepcopy(BOOK), 'formatos_compra': [
            {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8498382378?tag=davidporto-21', 'precio_centimos': 1895},
            {'formato': 'bolsillo', 'url': 'https://www.amazon.es/dp/8466300001?tag=davidporto-21', 'precio_centimos': 995}]}
        html = build.format_box(book, compact=True, trial=False)
        self.assertIn('data-purchase-format="bolsillo"', html)
        self.assertIn('<span>Bolsillo</span> <strong>9,95 €', html)
        del book['formatos_compra'][1]['precio_centimos']
        self.assertNotIn('data-purchase-format="bolsillo"', build.format_box(book, compact=True, trial=False))
        self.assertNotIn('data-purchase-format="bolsillo"', build.format_box(book, trial=False))

    def test_card_never_passes_four_rows_with_three_paper_formats(self):
        # 22/12 (#2689): tapa dura, blanda y bolsillo con precio, más Kindle y audiolibro, daban 5 filas en la tarjeta.
        book = {**copy.deepcopy(BOOK), 'formato_edicion': 'tapa-dura', 'formatos_compra': [
            {'formato': f, 'url': f'https://www.amazon.es/dp/{a}?tag=davidporto-21', 'precio_centimos': c}
            for f, a, c in (('tapa-dura', '8400000001', 2495), ('tapa-blanda', '8498382378', 1895), ('bolsillo', '8466300001', 995),
                            ('ebook', 'B00EBOOK01', 799), ('audiolibro', 'B00AUDIO01', 1599))]}
        html = build.format_box(book, compact=True, trial=False)
        self.assertEqual(html.count('data-purchase-format=') + html.count('data-missing-format='), 4)
        self.assertIn('data-purchase-format="tapa-dura"', html)  # la de esta edición
        self.assertIn('data-purchase-format="bolsillo"', html)  # y la más barata del resto
        self.assertNotIn('data-purchase-format="tapa-blanda"', html)
        self.assertEqual(build.format_box(book, trial=False).count('data-purchase-format='), 5)  # la ficha, todas


class PriceOutlierTests(unittest.TestCase):
    def test_paper_price_four_times_the_cheapest_goes_to_review(self):
        book = {'id': 'x', 'pvp_centimos': 2000, 'formatos_compra': [
            {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8400000000?tag=t', 'precio_centimos': 1900},
            {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/B00G9BVVCU?tag=t', 'precio_centimos': 31200},
            {'formato': 'ebook', 'url': 'https://www.amazon.es/dp/B00EBOOK01?tag=t', 'precio_centimos': 499}]}
        out = drop_price_outliers(book)
        self.assertEqual([(r['formato'], r['referencia_centimos']) for r in out], [('tapa-dura', 1900)])
        self.assertNotIn('precio_centimos', book['formatos_compra'][1])
        self.assertEqual(book['formatos_compra'][2]['precio_centimos'], 499)

    def test_normal_hardcover_premium_is_kept(self):
        book = {'id': 'x', 'formatos_compra': [
            {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8400000000?tag=t', 'precio_centimos': 1000},
            {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/8400000001?tag=t', 'precio_centimos': 3500}]}
        self.assertEqual(drop_price_outliers(book), [])

    def test_cheap_pocket_or_own_list_price_do_not_make_a_good_price_an_outlier(self):
        """26/12: «Niebla» (tapa dura 18,45 €, bolsillo 3,57 €) y un precio cercano a su PVP se quedan."""
        def libro(caro, barato, pvp=None):
            return {'id': 'x', 'pvp_centimos': pvp, 'formatos_compra': [
                {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/8400000001?tag=t', 'precio_centimos': caro},
                {'formato': 'bolsillo', 'url': 'https://www.amazon.es/dp/8400000000?tag=t', 'precio_centimos': barato}]}
        self.assertEqual(drop_price_outliers(libro(1845, 357, 375)), [])
        self.assertEqual(drop_price_outliers(libro(9500, 995, 10000)), [])
        self.assertEqual(len(drop_price_outliers(libro(19500, 995, 1045))), 1)

    def test_reseller_price_does_not_come_back_through_the_product_page_or_the_repairer(self):
        """26/12: el barrido quitaba la tapa dura a 312 € y la ficha leída la volvía a poner."""
        import reparar_en_origen
        book = {**copy.deepcopy(BOOK), 'pvp_centimos': None, 'formatos_compra': [
            {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8400000000?tag=t', 'precio_centimos': 1299,
             'fecha_verificacion': '2026-12-25'},
            {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/B00G9BVVCU?tag=t', 'fecha_verificacion': '2026-12-25'}]}
        record = {'estado': 'ok', 'fecha': '2026-12-25', 'amazon': {'tapa-dura': 'B00G9BVVCU'},
                  'ficha': {'precios': {'tapa-dura': 31200}}}
        apply_audit(book, record, 't')
        self.assertNotIn('precio_centimos', next(o for o in book['formatos_compra'] if o['formato'] == 'tapa-dura'))
        next(o for o in book['formatos_compra'] if o['formato'] == 'tapa-dura')['precio_centimos'] = 31200
        self.assertGreater(reparar_en_origen.repara_precios(book, None), 0)
        self.assertNotIn('precio_centimos', next(o for o in book['formatos_compra'] if o['formato'] == 'tapa-dura'))

    def test_sweep_cleans_saved_outliers_of_books_not_due_tonight(self):
        """22/12: 10 publicados de antes de la regla seguían con su tapa dura de revendedor hasta su turno semanal."""
        import reading_amazon_market as market
        now = datetime(2026, 12, 22, 2, 0, tzinfo=timezone.utc)
        book = {**copy.deepcopy(BOOK), 'estado': 'publicado', 'precios_amazon_revision': '2026-12-22',
                'pvp_centimos': None, 'formatos_compra': [
                    {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8400000000?tag=t', 'precio_centimos': 1299},
                    {'formato': 'tapa-dura', 'url': 'https://www.amazon.es/dp/B00G9BVVCU?tag=t', 'precio_centimos': 31200}]}
        catalogue = {'libros': [book]}
        _, stats = market.refresh_offers(catalogue, {'offers': []}, object(), 't', now, sweep_days=7)
        self.assertEqual(stats['requests'], 0)
        self.assertNotIn('precio_centimos', catalogue['libros'][0]['formatos_compra'][1])
        self.assertEqual([r['formato'] for r in stats['precio_raro']], ['tapa-dura'])


class TranslatedSynopsisTests(unittest.TestCase):
    def test_amazon_plain_synopsis_stops_at_the_english_version(self):
        spanish = ('Una mujer vuelve al pueblo donde nació para cuidar de su madre enferma y descubre los secretos '
                   'que la familia guardó durante décadas.')
        english = 'A woman returns to the village where she was born to care for her sick mother and finds old secrets.'
        text = spanish + '\n\nENGLISH DESCRIPTION\n\n' + english
        self.assertNotIn('ENGLISH', editorial_synopsis(text))
        self.assertNotIn('village', editorial_synopsis(text))
        self.assertNotIn('village', editorial_excerpt(text))

    def test_amazon_inline_english_header_also_ends_the_synopsis(self):
        spanish = ('Una mujer vuelve al pueblo donde nació para cuidar de su madre enferma y descubre los secretos '
                   'que la familia guardó durante décadas.')
        text = spanish + ' ENGLISH DESCRIPTION A woman returns to the village where she was born and finds old secrets.'
        self.assertEqual(editorial_synopsis(text), spanish)
        self.assertNotIn('village', editorial_excerpt(text))


if __name__ == '__main__':
    unittest.main()
