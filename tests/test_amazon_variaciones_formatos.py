"""Kindle, Audible y tapa dura se sacan de la FAMILIA de la edición (getVariations), no del título (14/12/2026).

Caso de control: isbn-9788417528973 «Sangre roja y poder azul» (ASIN 8417528970). Amazon vendía el Kindle (B0HS6PV9TV) y
la web solo la tapa blanda. Causas de clase:
  a) el título lleva la editorial y la colección («… (INCIPIT EDITORES)») y la búsqueda por título y autor no casa;
  b) buscar por título y autor es adivinar: Amazon ya agrupa los formatos del libro y los da por su ASIN (una petición);
  c) el relleno de los libros buscados con un método viejo iba a 1200 al día: ahora corre mientras quede tiempo de la carga.
Sin llamadas a Amazon: los payloads tienen la forma real de Creators getVariations (14/12/2026).
"""
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_amazon_market as m  # noqa: E402

NOW = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)
TAG = 'contrato-21'
TITULO = 'Sangre roja y poder azul: (El reinado de Alfonso XIII, 1902-1931) (INCIPIT EDITORES)'


def control(**extra):
    return {'id': 'isbn-9788417528973', 'estado': 'publicado', 'isbn13': '9788417528973', 'titulo': TITULO,
            'autores': ['Antonio Liz Vázquez'], 'editorial': 'Incipit Editores', 'formato_edicion': 'tapa-blanda',
            'fecha_publicacion': '2026-12-14', 'formatos_amazon_buscados': '2026-12-10',
            'formatos_compra': [{'formato': 'tapa-blanda', 'precio_centimos': 1600,
                                 'url': f'https://www.amazon.es/dp/8417528970?tag={TAG}'}], **extra}


def item(asin, title, binding, amount, ean=None, author='Liz, Antonio'):
    info = {'title': {'displayValue': title}, 'byLineInfo': {'contributors': [{'name': author, 'role': 'Autor'}]},
            'classifications': {'binding': {'displayValue': binding}}}
    if ean:
        info['externalIds'] = {'eans': {'displayValues': [ean]}, 'isbns': {'displayValues': ['8417528970']}}
    return {'asin': asin, 'itemInfo': info,
            'offersV2': {'listings': [{'condition': {'value': 'New'}, 'availability': {'type': 'IN_STOCK'},
                                       'price': {'money': {'amount': amount, 'currency': 'EUR'}}}]}}


def variations(*items):
    return {'itemsResult': {'items': list(items)}}


FAMILIA = variations(
    item('8417528970', TITULO, 'Tapa blanda', 16.0, ean='9788417528973'),
    item('B0HS6PV9TV', 'Sangre roja y poder azul. (El reinado de Alfonso XIII, 1902-1931)', 'Versión Kindle', 4.74),
    item('B0HS6PV9TW', 'Sangre roja y poder azul', 'Audible Audiolibro', 9.95, author='Narrador, Uno'),
)


class Proveedor:
    """Creators sin red: getVariations devuelve la familia; buscar por título y autor no encuentra nada (como en la realidad)."""
    def __init__(self, familia=FAMILIA):
        self.familia, self.calls = familia, []

    def __call__(self, book):
        self.calls.append('isbn')
        return {}

    def variations(self, asin):
        self.calls.append(('variations', asin))
        return self.familia

    def discover(self, book):
        self.calls.append('discover')
        return {}

    def discover_audio(self, book):
        self.calls.append('audio')
        return {}

    def items(self, asins):
        self.calls.append(('items', tuple(asins)))
        return {}


def carga(book, provider, now=NOW):
    catalogue = {'libros': [book]}
    _, stats = m.refresh_offers(catalogue, {'offers': []}, provider, TAG, now, sweep_days=1)
    return {o['formato']: o for o in book['formatos_compra']}, stats


class FamiliaDeLaEdicion(unittest.TestCase):
    def test_el_caso_de_control_queda_con_kindle_y_audio_aunque_el_titulo_no_case(self):
        libro = control()
        formatos, stats = carga(libro, Proveedor())
        self.assertEqual(set(formatos), {'tapa-blanda', 'ebook', 'audiolibro'})
        self.assertEqual(formatos['ebook']['url'].split('?')[0], 'https://www.amazon.es/dp/B0HS6PV9TV')
        self.assertEqual(formatos['ebook']['precio_centimos'], 474)
        self.assertEqual(libro['formatos_amazon_buscados'], '2026-12-15')

    def test_una_peticion_por_libro_y_sin_buscar_por_titulo(self):
        provider = Proveedor()
        carga(control(), provider)
        self.assertIn(('variations', '8417528970'), provider.calls)
        self.assertNotIn('discover', provider.calls)
        self.assertNotIn('audio', provider.calls, 'con la familia ya completa no se busca el audio')

    def test_el_titulo_ya_no_decide(self):
        """Con el mismo resultado se llega por título limpio, sucio o vacío de editorial: la búsqueda no interviene."""
        for titulo in (TITULO, 'Sangre roja y poder azul', 'Sangre roja y poder azul (El reinado de Alfonso XIII, 1902-1931)'):
            formatos, _ = carga(control(titulo=titulo), Proveedor())
            self.assertIn('ebook', formatos, titulo)

    def test_sin_familia_vuelve_a_la_busqueda_de_antes(self):
        provider = Proveedor(familia={})
        carga(control(), provider)
        self.assertIn('discover', provider.calls)

    def test_una_familia_de_otra_obra_no_se_acepta(self):
        """El ASIN preguntado debe ser esta edición (su EAN) o uno ya verificado: otro EAN, otra obra."""
        otra = variations(item('8417528970', 'Otro libro', 'Tapa blanda', 16.0, ean='9780000000002'),
                          item('B0HS6PV9TV', 'Otro libro', 'Versión Kindle', 4.74))
        self.assertEqual(m.family_of(control(formatos_compra=[]), otra, '8417528970'), {})
        formatos, _ = carga(control(formatos_compra=[], url_amazon_afiliada=None), Proveedor(familia=otra))
        self.assertNotIn('ebook', formatos)

    def test_la_edicion_de_papel_ajena_de_la_familia_no_pisa_la_propia(self):
        """Una tapa blanda con otro ISBN-10 es otra edición: el precio de la nuestra no cambia."""
        ajena = variations(item('8417528970', TITULO, 'Tapa blanda', 16.0, ean='9788417528973'),
                           item('1234567890', TITULO, 'Tapa blanda', 7.0))
        formatos, _ = carga(control(), Proveedor(familia=ajena))
        self.assertEqual(formatos['tapa-blanda']['precio_centimos'], 1600)

    def test_family_of_traduce_las_encuadernaciones(self):
        self.assertEqual(m.family_of(control(), FAMILIA, '8417528970'),
                         {'8417528970': 'tapa-blanda', 'B0HS6PV9TV': 'ebook', 'B0HS6PV9TW': 'audiolibro'})


class RellenoPorTiempo(unittest.TestCase):
    def libros(self, n):
        return [dict(control(id=f'isbn-{i}', fecha_publicacion=f'2026-01-{i + 1:02d}', formatos_amazon_buscados='2026-12-08', precios_amazon_revision='2026-12-15')) for i in range(n)]

    def test_todos_los_buscados_con_el_metodo_viejo_tocan_y_los_recientes_primero(self):
        libros = self.libros(5)
        self.assertEqual(m.discovery_reason(libros[0], NOW), 'metodo')
        self.assertEqual([b['id'] for b in m.discovery_queue(libros, NOW, '2026-12-15')], [f'isbn-{i}' for i in range(4, -1, -1)])

    def test_agotado_el_tiempo_el_relleno_se_corta_y_lo_demas_sigue(self):
        libros = self.libros(3)
        nuevo = dict(control(id='isbn-nuevo', formatos_amazon_buscados=None), precios_amazon_revision='2026-12-14')
        catalogue = {'libros': libros + [nuevo]}
        provider = Proveedor()
        with patch.object(m, 'BACKFILL_MINUTES', -1):
            _, stats = m.refresh_offers(catalogue, {'offers': []}, provider, TAG, NOW, sweep_days=7)
        self.assertTrue(stats.get('relleno_cortado_por_tiempo'))
        self.assertEqual(nuevo['formatos_amazon_buscados'], '2026-12-15', 'un libro nuevo se busca siempre')
        self.assertTrue(all(b['formatos_amazon_buscados'] == '2026-12-08' for b in libros), 'el relleno vuelve mañana')

    def test_el_tiempo_cabe_en_la_ventana_del_job(self):
        """BACKFILL_MINUTES no es un tope de Amazon: 90 min dejan 150 de los 240 del job para precios, portadas y publicar."""
        self.assertLessEqual(m.BACKFILL_MINUTES, 120)
        self.assertGreater(m.BACKFILL_BOOKS_PER_DAY, 3000)


if __name__ == '__main__':
    unittest.main()
