"""Los formatos hermanos de un libro (Kindle, Audible, tapa dura) se sacan de getVariations (14/12/2026).

Caso de control: 9788417528973 «Sangre roja y poder azul» (ASIN 8417528970). Amazon vende su Kindle (B0HS6PV9TV) y la web
solo enseñaba la tapa blanda. Causas de clase: la búsqueda del Kindle con título y autor devolvía vacío («Antonio Liz
Vázquez» no casa), solo se leían 60 fichas al día y el relleno iba a 1200 libros al día. getVariations da todos los
formatos del mismo libro desde su ASIN, en una petición, sin depender del título.
Sin llamadas a Amazon.
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_amazon_market as m  # noqa: E402
from reading_titles import titulo_sin_editorial  # noqa: E402

NOW = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)
TAG = 'contrato-21'
TITULO = 'Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931) (INCIPIT EDITORES)'


def control():
    return {'id': 'isbn-9788417528973', 'estado': 'publicado', 'isbn13': '9788417528973', 'titulo': TITULO,
            'autores': ['Antonio Liz Vázquez'], 'editorial': 'Incipit Editores', 'formato_edicion': 'tapa-blanda',
            'fecha_publicacion': '2020-01-01', 'formatos_amazon_buscados': '2026-12-10',
            'formatos_compra': [{'formato': 'tapa-blanda', 'url': f'https://www.amazon.es/dp/8417528970?tag={TAG}',
                                 'precio_centimos': 1600}]}


def item(asin, title, binding, amount, author='Liz Vázquez, Antonio', languages=('Español',)):
    info = {'title': {'displayValue': title}, 'classifications': {'binding': {'displayValue': binding}},
            'byLineInfo': {'contributors': [{'name': author, 'role': 'Autor'}]}}
    if languages:
        info['contentInfo'] = {'languages': {'displayValues': [{'displayValue': l, 'type': 'Publicado'} for l in languages]}}
    return {'asin': asin, 'itemInfo': info,
            'offersV2': {'listings': [{'condition': {'value': 'New'}, 'availability': {'type': 'IN_STOCK'},
                                       'price': {'money': {'amount': amount, 'currency': 'EUR'}}}]}}


def variations(*items):
    return {'variationsResult': {'items': list(items), 'variationSummary': {'variationCount': len(items)}}}


CONTROL_PAYLOAD = variations(
    item('8417528970', TITULO, 'Tapa blanda', 16.0),
    item('B0HS6PV9TV', 'Sangre roja y poder azul. (El reinado de Alfonso XIII, 1902-1931)', 'Versión Kindle', 5.99))


class VariacionesTests(unittest.TestCase):
    def test_el_kindle_del_caso_de_control_sale_de_las_variaciones(self):
        got = {o['formato']: o for o in m.variation_offers(control(), CONTROL_PAYLOAD, TAG, NOW)}
        self.assertEqual(got['ebook']['precio_centimos'], 599)
        self.assertIn('B0HS6PV9TV', got['ebook']['url'])
        self.assertIn(f'tag={TAG}', got['ebook']['url'])

    def test_tapa_dura_y_audible_hermanos_se_toman_y_no_se_inventan(self):
        payload = variations(
            item('8417528970', TITULO, 'Tapa blanda', 16.0),
            item('B0AAAAAAA1', 'Sangre roja y poder azul', 'Tapa dura', 24.0),
            item('B0AAAAAAA2', 'Sangre roja y poder azul', 'Audible Audiolibro', 9.8, languages=None))
        got = {o['formato'] for o in m.variation_offers(control(), payload, TAG, NOW)}
        self.assertEqual(got, {'tapa-blanda', 'tapa-dura', 'audiolibro'})

    def test_otro_idioma_otro_tomo_y_sin_precio_se_descartan(self):
        payload = variations(
            item('B0BBBBBBB1', 'Sangre roja y poder azul', 'Versión Kindle', 5.0, languages=('Inglés',)),
            item('B0BBBBBBB2', 'Otro libro distinto', 'Versión Kindle', 5.0),
            item('B0BBBBBBB3', 'Sangre roja y poder azul', 'Versión Kindle', 5.0, author='Otra, Persona'))
        self.assertEqual(m.variation_offers(control(), payload, TAG, NOW), [])
        sin_precio = item('B0BBBBBBB4', 'Sangre roja y poder azul', 'Versión Kindle', 5.0)
        sin_precio['offersV2'] = {'listings': []}
        self.assertEqual(m.variation_offers(control(), variations(sin_precio), TAG, NOW), [])

    def test_una_respuesta_vacia_o_rara_no_rompe(self):
        for payload in ({}, {'errors': [{'code': 'InvalidParameterValue'}]}, {'variationsResult': None},
                        {'variationsResult': {'items': [None, 3, {}]}}):
            self.assertEqual(m.variation_offers(control(), payload, TAG, NOW), [], payload)


class Proveedor:
    """Reproduce lo que Amazon dijo para el caso de control: la búsqueda con autor viene vacía."""
    def __init__(self, variations_error=None):
        self.calls, self.variations_error = [], variations_error

    def items(self, asins):
        self.calls.append(('items', tuple(asins)))
        return {'itemsResult': {'items': [item('8417528970', TITULO, 'Tapa blanda', 16.0)]}}

    def variations(self, asin):
        self.calls.append(('variations', asin))
        if self.variations_error:
            raise self.variations_error
        return CONTROL_PAYLOAD

    def discover(self, book):
        self.calls.append(('discover', book['id']))
        return {}

    def discover_title(self, book):
        self.calls.append(('discover_title', book['id']))
        return {}

    def discover_audio(self, book):
        self.calls.append(('audio', book['id']))
        return {}


class CargaTests(unittest.TestCase):
    def carga(self, provider, libro=None):
        libro = libro or control()
        m.refresh_offers({'libros': [libro]}, {}, provider, TAG, NOW, sweep_days=1)
        return libro

    def test_tras_la_carga_el_caso_de_control_tiene_kindle(self):
        libro = self.carga(Proveedor())
        self.assertEqual({o['formato'] for o in libro['formatos_compra']}, {'tapa-blanda', 'ebook'})
        self.assertEqual(next(o for o in libro['formatos_compra'] if o['formato'] == 'ebook')['precio_centimos'], 599)

    def test_con_kindle_de_las_variaciones_no_se_gasta_la_busqueda_del_kindle(self):
        provider = Proveedor()
        self.carga(provider)
        self.assertIn(('variations', '8417528970'), provider.calls)
        self.assertNotIn(('discover', 'isbn-9788417528973'), provider.calls)

    def test_si_las_variaciones_no_traen_kindle_se_busca_por_autor_y_luego_solo_por_titulo(self):
        provider = Proveedor()
        provider.variations = lambda asin: variations(item('8417528970', TITULO, 'Tapa blanda', 16.0))
        provider.calls = []
        self.carga(provider)
        llamadas = [c[0] for c in provider.calls]
        self.assertLess(llamadas.index('discover'), llamadas.index('discover_title'))

    def test_un_400_de_la_consulta_de_variaciones_aparta_el_libro_no_la_carga(self):
        provider = Proveedor(variations_error=RuntimeError('Amazon Creators HTTP 400'))
        otro = dict(control(), id='isbn-9788417528973-bis')
        market, stats = m.refresh_offers({'libros': [control(), otro]}, {}, provider, TAG, NOW, sweep_days=1)
        self.assertNotEqual(stats.get('status'), 'provider_unavailable')
        self.assertEqual(stats['updated'], 2)
        self.assertEqual(stats['errores_amazon'].get('Amazon Creators HTTP 400'), 2)

    def test_el_corte_del_proveedor_si_para_la_carga(self):
        provider = Proveedor(variations_error=m.Unavailable('Amazon Creators unavailable'))
        _, stats = m.refresh_offers({'libros': [control()]}, {}, provider, TAG, NOW, sweep_days=1)
        self.assertEqual(stats.get('status'), 'provider_unavailable')


class RitmoTests(unittest.TestCase):
    def test_el_relleno_no_tiene_tope_propio_solo_el_cupo_de_amazon(self):
        self.assertGreaterEqual(m.BACKFILL_BOOKS_PER_DAY, m.AMAZON_DAILY_LIMIT)
        libros = [dict(control(), id=f'isbn-{i}', formatos_amazon_buscados='2026-12-10') for i in range(3000)]
        self.assertEqual(len(m.discovery_queue(libros, NOW, '2026-12-15')), 3000)

    def test_el_dia_del_metodo_nuevo_repite_la_busqueda_de_lo_buscado_antes(self):
        self.assertEqual(m.discovery_reason(control(), NOW), 'metodo')


class EditorialEnElTituloTests(unittest.TestCase):
    def test_la_editorial_propia_al_final_se_quita(self):
        self.assertEqual(titulo_sin_editorial(TITULO, 'Incipit Editores'),
                         'Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931)')
        self.assertEqual(titulo_sin_editorial('Tardes de otoño (Montena)', 'Montena'), 'Tardes de otoño')

    def test_lo_que_no_es_su_editorial_se_queda(self):
        for titulo, editorial in (('Freud y el matrimonio (Serie ENDEBATE)', 'Debate'), ('Dune (Edición limitada)', 'Debate'),
                                  ('Tardes de otoño (Montena)', 'Alfaguara'), ('Tardes de otoño (Montena)', ''),
                                  ('Tardes de otoño', 'Montena'), ('(Montena)', 'Montena'), (None, 'Montena')):
            self.assertIsNone(titulo_sin_editorial(titulo, editorial), (titulo, editorial))

    def test_la_regla_de_reparar_en_origen_usa_el_mismo_detector_y_es_idempotente(self):
        import reparar_en_origen as origen
        libro = control()
        libro['descripcion_breve'] = TITULO + ', de Antonio Liz Vázquez. Edición de Incipit Editores.'
        self.assertEqual(origen.reparar([libro]), {'editorial_en_titulo': 1})
        self.assertNotIn('INCIPIT', libro['titulo'])
        self.assertTrue(libro['descripcion_breve'].startswith('Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931), de'))
        self.assertEqual(origen.sin_reparar(libro), [])
        self.assertEqual(origen.reparar([libro]), {})

    def test_la_consulta_a_amazon_es_la_misma_con_o_sin_editorial(self):
        limpio = dict(control(), titulo=titulo_sin_editorial(TITULO, 'Incipit Editores'))
        self.assertEqual(m.search_title(control()), m.search_title(limpio))


if __name__ == '__main__':
    unittest.main()
