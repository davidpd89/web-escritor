"""Fichas de Amazon sin navegador: el extractor da lo mismo sobre el HTML plano (amazon_plano) y el hilo que las lee
(amazon_fichas_planas) cede al Edge cuando Amazon frena, sin perder ni repetir libros."""
import shutil
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_fichas_planas as planas  # noqa: E402
import amazon_plano  # noqa: E402
from reading_amazon_market import audit_book, edge_extract, page_cover_url  # noqa: E402

FICHA = '''<html><head><title>Libro de prueba : Gómez, Ana: Amazon.es: Libros</title></head><body>
<span id="productTitle"> Libro de prueba </span>
<img alt="x" src="https://m.media-amazon.com/images/I/31peque._SY445_.jpg" data-old-hires="https://m.media-amazon.com/images/I/71grande._SL1500_.jpg" id="landingImage" data-a-dynamic-image="{&quot;https://m.media-amazon.com/images/I/71grande._SY342_.jpg&quot;:[342,225]}">
<div id="tmmSwatches"><ul>
  <li class="swatchElement"><a href="/dp/B0KINDLE01"><span class="slot-title">Versión Kindle</span></a></li>
  <li class="swatchElement selected"><a href="/dp/8412818067"><span class="slot-title">Tapa blanda</span></a></li></ul></div>
<div id="detailBullets_feature_div"><ul>
  <li><span>Idioma &rlm; : &lrm;</span> <span>Español</span></li>
  <li><span>Longitud de impresión &rlm; : &lrm;</span> <span>176 páginas</span></li>
  <li><span>Opiniones de los clientes &rlm; : &lrm;</span> <span>5,0 de 5</span><script>P.when('A').execute(1)</script></li></ul></div>
</body></html>'''


@unittest.skipUnless(shutil.which('node') and amazon_plano.carpeta_modulos(), 'sin node o cheerio')
class PlanoTest(unittest.TestCase):
    def test_da_el_mismo_bloque_que_el_navegador(self):
        documento = amazon_plano.fetch('https://www.amazon.es/dp/8412818067', pedir=lambda url: FICHA)
        datos = edge_extract(documento)
        self.assertEqual([f['asin'] for f in datos['formatos']], ['B0KINDLE01', '8412818067'])
        self.assertEqual((datos['detalles']['Idioma'], datos['detalles']['Longitud de impresión']), ('Español', '176 páginas'))
        self.assertEqual(datos['detalles']['Opiniones de los clientes'], '5,0 de 5')  # sin el código de al lado
        self.assertEqual((datos['titulo'], datos['portada']), ('Libro de prueba', '71grande'))

    def test_la_portada_es_la_grande(self):
        self.assertEqual(page_cover_url(amazon_plano.portada_grande(FICHA)), 'https://m.media-amazon.com/images/I/71grande.jpg')
        self.assertEqual(amazon_plano.portada_grande('<img id="landingImage" src="x.jpg">'), '<img id="landingImage" src="x.jpg">')

    def test_audit_book_no_nota_la_diferencia(self):
        libro = {'id': 'isbn-9788412818062', 'isbn13': '9788412818062', 'titulo': 'Libro de prueba', 'formatos_compra': []}
        registro = audit_book(libro, lambda url: amazon_plano.fetch(url, pedir=lambda _u: FICHA), '2026-12-25')
        self.assertEqual((registro['estado'], registro['amazon']), ('ok', {'tapa-blanda': '8412818067', 'ebook': 'B0KINDLE01'}))
        self.assertEqual(registro['ficha']['paginas'], 176)

    def test_una_pagina_que_no_existe_es_404(self):
        with self.assertRaises(HTTPError):
            amazon_plano.con_bloque('<title>Página no encontrada</title>', 'https://www.amazon.es/dp/X')


@unittest.skipUnless(shutil.which('node') and amazon_plano.carpeta_modulos(), 'sin node o cheerio')
class PlazoTest(unittest.TestCase):
    def test_una_ficha_que_cuelga_el_lector_no_para_la_cola(self):
        with tempfile.TemporaryDirectory() as tmp:
            colgado = Path(tmp) / 'colgado.mjs'
            colgado.write_text('setInterval(() => {}, 1000);', encoding='utf-8')
            lector = amazon_plano.Extractor()
            self.addCleanup(lector.borrar)
            with mock.patch.object(amazon_plano, 'DOM', colgado), mock.patch.object(amazon_plano, 'PLAZO', 1), \
                    self.assertRaisesRegex(OSError, 'sin respuesta en 1 s'):
                lector.extraer(FICHA, 'https://www.amazon.es/dp/X')
            self.assertIsNone(lector.proceso)
            self.assertEqual(lector.extraer(FICHA, 'https://www.amazon.es/dp/8412818067')['titulo'], 'Libro de prueba')


class LigeroTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node') and amazon_plano.carpeta_modulos(), 'sin node o cheerio')
    def test_da_el_mismo_bloque_que_la_peticion_normal_y_reabre_tras_un_fallo(self):
        import amazon_edge
        lector = amazon_edge.LectorLigero()
        abiertas, cerradas = [], []
        lector.abrir = lambda: abiertas.append(1) or setattr(lector, 'ws', object())
        lector.cerrar = lambda: cerradas.append(1) or setattr(lector, 'ws', None)
        lector.cargar = lambda url: None
        lector.evaluar = lambda js: FICHA
        url = 'https://www.amazon.es/dp/8412818067'
        self.assertEqual(edge_extract(lector.fetch(url)), edge_extract(amazon_plano.fetch(url, pedir=lambda _u: FICHA)))

        def caida(js):
            raise RuntimeError('websocket cerrado')
        lector.evaluar = caida
        with self.assertRaises(OSError):
            lector.fetch(url)
        self.assertEqual((len(abiertas), len(cerradas)), (1, 1))


class ParaleloTest(unittest.TestCase):
    URL = 'https://www.amazon.es/dp/%s'

    def test_junta_las_peticiones_y_da_a_cada_hilo_la_suya(self):
        import amazon_edge
        tandas = []

        class Ligero:
            def varias(self, urls):
                tandas.append(len(urls))
                time.sleep(0.02)
                return {u: HTTPError(u, 503, 'Amazon', None, None) if u.endswith('B') else u for u in urls}
        lector = amazon_edge.LectorParalelo(Ligero(), tanda=4)
        original, amazon_plano.con_bloque = amazon_plano.con_bloque, lambda html, url: html
        self.addCleanup(setattr, amazon_plano, 'con_bloque', original)
        urls = [self.URL % x for x in 'ABCDEFGHA']  # la última repite: dos hilos pueden pedir la misma

        def pedir(u):
            try:
                return lector.fetch(u)
            except HTTPError as exc:
                return exc.code
        with ThreadPoolExecutor(len(urls)) as hilos:
            self.assertEqual(list(hilos.map(pedir, urls)), [503 if u.endswith('B') else u for u in urls])
        self.assertLess(len(tandas), len(urls))
        self.assertLessEqual(max(tandas), 4)

    def test_si_se_pierde_la_pestana_nadie_se_queda_esperando(self):
        import amazon_edge

        class Caido:
            def varias(self, urls):
                raise OSError('websocket cerrado')
        lector = amazon_edge.LectorParalelo(Caido())

        def pedir(u):
            with self.assertRaises(OSError):
                lector.fetch(u)
            return True
        with ThreadPoolExecutor(5) as hilos:
            self.assertEqual(list(hilos.map(pedir, 'abcde', timeout=5)), [True] * 5)

    def test_la_pestana_devuelve_html_y_codigos(self):
        import amazon_edge
        ligero, cargadas = amazon_edge.LectorLigero(), []
        ligero.abrir = lambda: setattr(ligero, 'ws', object())
        ligero.cargar = cargadas.append
        ligero.evaluar = lambda js: [['a', 200, '<html>'], ['b', 429, ''], ['c', 0, 'TimeoutError']]
        llegadas = ligero.varias(['a', 'b', 'c'])
        self.assertEqual((llegadas['a'], llegadas['b'].code, type(llegadas['c'])), ('<html>', 429, OSError))
        ligero.varias(['a', 'b', 'c'])
        self.assertEqual(cargadas, ['a'], 'la pestaña se lleva a Amazon una vez, no en cada tanda')


class HiloTest(unittest.TestCase):
    def test_con_varios_hilos_un_freno_devuelve_a_la_cola_solo_lo_frenado(self):
        veces = {}

        def leer(b, dia):
            veces[b['id']] = veces.get(b['id'], 0) + 1
            return None if b['id'] == '3' and veces['3'] == 1 else {'estado': 'ok', 'fecha': dia}
        cola = [{'id': str(n)} for n in range(10)]
        f = planas.FichasPlanas(leer, lambda data, vistos, ahora: list(cola), dict, lambda r: None, ZoneInfo('Europe/Madrid'),
                                espera=(0.01, 0.01), ritmo=(0.01, 0.02), hilos=4)
        self.addCleanup(f.terminar)
        f.actualizar({}, {})
        self.esperar(lambda: f.leidas == 10)
        self.assertEqual((f.hilos, veces['3'], sum(veces.values())), (2, 2, 11))

    def crear(self, leer, cola, registro=None, espera=(0.01, 0.01)):
        self.guardado = {}
        f = planas.FichasPlanas(leer, lambda data, vistos, ahora: [b for b in cola if b['id'] not in vistos],
                                lambda: dict(registro or {}), self.guardado.update, ZoneInfo('Europe/Madrid'), espera=espera, ritmo=(0.01, 0.02))
        self.addCleanup(f.terminar)
        return f

    def esperar(self, condicion):
        limite = time.monotonic() + 5
        while not condicion() and time.monotonic() < limite:
            time.sleep(0.01)
        self.assertTrue(condicion())

    def test_lee_la_cola_entera_y_entrega_las_fichas(self):
        f = self.crear(lambda b, dia: {'estado': 'ok', 'fecha': dia, 'asin': b['id']}, [{'id': 'a'}, {'id': 'b'}])
        f.actualizar({}, {})
        self.esperar(lambda: f.leidas == 2)
        f.terminar()
        self.assertEqual([r['asin'] for r in f.leidas_sin_recoger()], ['a', 'b'])
        self.assertEqual(sorted(self.guardado), ['a', 'b'])

    def test_si_amazon_frena_cede_al_edge_y_reintenta_el_mismo_libro(self):
        pedidos, seguir = [], threading.Event()

        def leer(b, dia):
            pedidos.append(b['id'])
            return None if len(pedidos) == 1 else {'estado': 'http_503', 'fecha': dia} if len(pedidos) == 2 else {'estado': 'ok', 'fecha': dia}
        f = self.crear(leer, [{'id': 'a'}, {'id': 'b'}], espera=(0.2, 0.2))
        self.assertEqual(f.despacio, 0.01, 'arranca ya al ritmo que Amazon admite, sin esperar a un freno')
        f.actualizar({}, {})
        self.esperar(lambda: len(pedidos) == 1 and not f.activa)
        self.esperar(lambda: f.leidas == 2)
        self.assertEqual(f.despacio, 0.02, 'dos frenos: la pausa se dobla y sigue pidiendo más despacio aunque Amazon ya responda')
        self.assertEqual(pedidos, ['a', 'a', 'a', 'b'])
        self.assertEqual({r['estado'] for r in f.vistas().values()}, {'ok'})
        seguir.set()

    def test_un_fallo_raro_no_para_la_cola(self):
        def leer(b, dia):
            if b['id'] == 'a':
                raise ValueError('ficha rara')
            return {'estado': 'ok', 'fecha': dia}
        f = self.crear(leer, [{'id': 'a'}, {'id': 'b'}])
        f.actualizar({}, {})
        self.esperar(lambda: f.leidas == 1)
        self.assertEqual(sorted(f.vistas()), ['b'])

    def test_lo_ya_publicado_queda_en_resumen_y_no_se_vuelve_a_publicar(self):
        registro = {'a': {'fecha': '2026-12-20', 'estado': 'ok', 'asin': 'X', 'sinopsis_v': 2, 'precios_v': 2, 'ficha': {'paginas': 9}},
                    'b': {'fecha': '2026-12-21', 'estado': 'ok', 'asin': 'Y'}}
        f = self.crear(None, [], registro)
        f.actualizar({}, {'a': {'fecha': '2026-12-20'}, 'b': {'fecha': '2026-12-01'}})
        vistas = f.vistas()
        self.assertEqual(vistas['a'], {'fecha': '2026-12-20', 'estado': 'ok', 'asin': 'X', 'sinopsis_v': 2, 'precios_v': 2, 'resumen': True})
        self.assertEqual(sorted(planas.publicables(vistas)), ['b'])

    def test_una_lectura_que_no_llego_a_main_se_vuelve_a_leer(self):
        registro = {i: {'fecha': '2026-12-25', 'estado': 'ok', 'ficha_v': 1, 'resumen': True} for i in 'abc'}
        f = self.crear(None, [], registro)
        f.actualizar({}, {'a': {'fecha': '2026-12-23'}, 'b': {'fecha': '2026-12-25', 'ficha_v': 1}, 'd': {'fecha': '2026-12-20'}})
        self.assertEqual(sorted(f.vistas()), ['b', 'c'])  # c aún no está en main: no se sabe

    def test_releida_el_mismo_dia_con_extractor_nuevo_sigue_por_publicar(self):
        f = self.crear(None, [], {'a': {'fecha': '2026-12-25', 'estado': 'ok', 'ficha_v': 1, 'ficha': {'paginas': 9}}})
        f.actualizar({}, {'a': {'fecha': '2026-12-25'}})
        self.assertEqual(sorted(planas.publicables(f.vistas())), ['a'])
        f.actualizar({}, {'a': {'fecha': '2026-12-25', 'ficha_v': 1}})
        self.assertEqual(planas.publicables(f.vistas()), {})

    def test_el_edge_comparte_la_cola_sin_repetir(self):
        f = self.crear(None, [])
        f._cola = [{'id': 'a'}, {'id': 'b'}, {'id': 'c'}]
        [libro] = f.siguiente()
        f.quitar(libro)
        self.assertEqual((libro['id'], [b['id'] for b in f._cola]), ('b', ['a', 'c']))
        f._cola = [{'id': 'a'}]
        self.assertEqual(f.siguiente(), [])

    def test_manda_la_ficha_mas_reciente_y_a_igual_fecha_la_del_edge(self):
        plano = {'a': {'fecha': '2026-12-25', 'de': 'plano'}, 'b': {'fecha': '2026-12-25', 'de': 'plano'}}
        edge = {'a': {'fecha': '2026-12-25', 'de': 'edge'}, 'b': {'fecha': '2026-12-20', 'de': 'edge'}}
        self.assertEqual({i: r['de'] for i, r in planas.mas_reciente(plano, edge).items()}, {'a': 'edge', 'b': 'plano'})
        plano['a']['ficha_v'] = 1  # releída hoy con el extractor nuevo: la del Edge de esta mañana no la tapa
        self.assertEqual(planas.mas_reciente(plano, edge)['a']['de'], 'plano')


if __name__ == '__main__':
    unittest.main()
