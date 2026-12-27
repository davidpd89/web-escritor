"""Ficha de amazon.es leída por el lector Edge (scripts/amazon_edge.py): formatos, precios, Audible y detalles."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_amazon_market import apply_audit, audit_book, page_ficha, page_is_captcha, reading_age, swatch_formats  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_edge', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

BOOK = {'id': 'lib-x', 'titulo': 'Libro de prueba', 'isbn13': '9788498382372', 'estado': 'publicado',
        'formato_edicion': 'tapa-blanda',
        'formatos_compra': [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/8498382378?tag=t', 'precio_centimos': 1990}]}


def page(data, title='Libro de prueba'):
    block = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return f'<span id="productTitle">{title}</span>\n<script type="application/json" id="edge-extract">{block}</script>'


FICHA = {
    'formatos': [
        {'nombre': 'Kindle', 'asin': 'B0KINDLE01', 'precio': '9,49 €'},
        {'nombre': 'Audiolibro', 'asin': 'B0AUDIO001', 'precio': '0,00 €', 'socio': True},
        {'nombre': 'Tapa blanda', 'asin': '8498382378', 'precio': '19,90 €', 'seleccionado': True},
        {'nombre': 'Libro de bolsillo', 'asin': 'B0BOLSI001', 'precio': '12,30 €'},
        {'nombre': 'CD de audio', 'asin': 'B0CD000001', 'precio': '25,00 €'},
    ],
    'detalles': {'Editorial': 'Molino; N.º 1 edición (20 marzo 2025)', 'Fecha de publicación': '20 marzo 2025',
                 'Longitud de impresión': '496 páginas', 'Edad de lectura': 'Edad sugerida por los clientes: A partir de 16 años',
                 'Libro 5 de 5': 'Saga de prueba'},
    'mas_vendidos': [{'puesto': 71, 'categoria': 'Libros'}],
    'migas': ['Libros', 'Juvenil'],
}
AUDIBLE = {'formatos': [], 'precios_audible': ['0,00 €', '18,99 €']}


class EdgeFichaTests(unittest.TestCase):
    def test_formats_skip_audio_cd_and_pocket_does_not_take_paperback(self):
        found = swatch_formats(page(FICHA), '8498382378')
        self.assertEqual(found['tapa-blanda'], '8498382378')
        self.assertEqual(found['ebook'], 'B0KINDLE01')
        self.assertEqual(found['audiolibro'], 'B0AUDIO001')
        self.assertNotIn('B0CD000001', found.values())
        self.assertEqual(found['bolsillo'], 'B0BOLSI001')

    def test_ficha_details(self):
        ficha = page_ficha(page(FICHA))
        self.assertEqual(ficha['edad'], {'texto': 'Edad sugerida por los clientes: A partir de 16 años', 'min': 16, 'max': None, 'fuente': 'clientes'})
        self.assertEqual((ficha['paginas'], ficha['fecha_publicacion'], ficha['editorial']), (496, '2025-03-20', 'Molino'))
        self.assertEqual(ficha['saga'], {'nombre': 'Saga de prueba', 'numero': 5, 'total': 5})
        self.assertEqual(ficha['bolsillo'], {'asin': 'B0BOLSI001', 'precio_centimos': 1230})
        self.assertEqual(ficha['precios'], {'tapa-blanda': 1990, 'ebook': 949})
        self.assertEqual(page_ficha('<html></html>'), {})

    def test_age_range_in_months(self):
        self.assertEqual((reading_age('De 18 meses a 3 años')['min'], reading_age('De 18 meses a 3 años')['max']), (1, 3))
        self.assertEqual((reading_age('6 - 8 años')['min'], reading_age('6 - 8 años')['max']), (6, 8))

    def test_captcha_flag_of_the_block(self):
        self.assertTrue(page_is_captcha(page({'captcha': True})))
        self.assertFalse(page_is_captcha(page(FICHA)))

    def test_audible_public_price_reaches_the_audiobook_option_without_price(self):
        def fetch(url):
            return page(AUDIBLE) if url.endswith('B0AUDIO001') else page(FICHA)
        record = audit_book({**BOOK}, fetch, '2026-12-21')
        self.assertEqual(record['ficha']['precios']['audiolibro'], 1899)
        book = json.loads(json.dumps(BOOK))
        book['formatos_compra'].append({'formato': 'audiolibro', 'url': 'https://www.amazon.es/dp/B0AUDIO001?tag=t'})
        apply_audit(book, record, 't')
        prices = {o['formato']: o.get('precio_centimos') for o in book['formatos_compra']}
        self.assertEqual(prices['audiolibro'], 1899)
        self.assertEqual(prices['tapa-blanda'], 1990)  # el precio que ya tenía no se toca
        self.assertEqual(prices['ebook'], 949)  # formato añadido con el precio leído

    def test_single_format_page_takes_the_buy_box_price(self):
        # Sin selector de formatos el precio solo está en la caja de compra: es el de la propia ficha.
        sola = {**FICHA, 'formatos': [], 'precio': '17,95 €'}
        record = audit_book({**BOOK}, lambda url: page(sola), '2026-12-22')
        self.assertEqual(record['ficha']['precios'], {'tapa-blanda': 1795})
        # Con selector manda el precio de la opción; la caja no lo pisa.
        con = audit_book({**BOOK}, lambda url: page({**FICHA, 'precio': '1,00 €'}), '2026-12-22')
        self.assertEqual(con['ficha']['precios']['tapa-blanda'], 1990)

    def test_only_member_price_is_never_published(self):
        def fetch(url):
            return page({'formatos': [], 'precios_audible': ['0,00 €']}) if url.endswith('B0AUDIO001') else page(FICHA)
        record = audit_book({**BOOK}, fetch, '2026-12-21')
        self.assertNotIn('audiolibro', record['ficha']['precios'])

    def test_run_reads_with_the_edge_reader(self):
        for pausa in (None, 'motivo'):
            fake = mock.Mock()
            fake.fetch.return_value = '<html></html>'
            with mock.patch.dict(sys.modules, {'amazon_edge': fake}), mock.patch.object(audit, 'loop') as loop, \
                 mock.patch.object(audit, 'altas_en_pausa', return_value=pausa), \
                 mock.patch.object(audit, 'arrancar_barrido') as barrido, mock.patch.object(audit, 'anotar_pid_lector'):
                barrido.return_value = (mock.Mock(), mock.Mock())
                audit.main(['run', '--barrido', '1'])
            loop.assert_called_once()
            args, fetch, barredor, _autores, sueltos, planas, nuevos, _lotes, _pantalla = loop.call_args.args
            fetch('https://www.amazon.es/dp/8498382378')
            fake.fetch.assert_called_once()
            fake.cerrar.assert_called_once()
            self.assertIsNotNone(planas)
            # En pausa, nada de lo que busca libros nuevos; las fichas de los publicados, con la pestaña ligera.
            self.assertEqual([x is None for x in (barredor, sueltos, nuevos)], [bool(pausa)] * 3)
            self.assertEqual((barrido.called, fake.LectorLigero.called), (not pausa, True))  # los autores, siempre en ligero
            # 26/12: autores, altas y lotes comparten una pestaña; con una cada uno, Edge guardaba cinco abiertas.
            self.assertEqual(fake.LectorLigero.call_count, 2 if pausa else 1)


AUDIT_SPEC = importlib.util.spec_from_file_location('reading_amazon_audit_ficha', Path(__file__).resolve().parents[1] / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(AUDIT_SPEC)
AUDIT_SPEC.loader.exec_module(audit)


class FichaAlCatalogo(unittest.TestCase):
    """ADR 0011, fase 2: la edad y el PVP que trae la ficha llegan al libro, sin pisar lo que ya hay."""

    def record(self, **ficha):
        return {'estado': 'ok', 'asin': '8498382378', 'fecha': '2026-12-21', 'ficha': ficha}

    def test_pvp_from_page(self):
        self.assertEqual(page_ficha(page({**FICHA, 'pvp': '20,95'}))['pvp_centimos'], 2095)
        self.assertNotIn('pvp_centimos', page_ficha(page({**FICHA, 'pvp': '0,50'})))
        self.assertNotIn('pvp_centimos', page_ficha(page(FICHA)))

    def test_age_text(self):
        self.assertEqual(audit.age_text({'min': 16, 'max': None}), 'A partir de 16 años')
        self.assertEqual(audit.age_text({'min': 3, 'max': 5}), 'De 3 a 5 años')
        self.assertEqual(audit.age_text({'min': 1, 'max': None}), 'A partir de 1 año')
        self.assertIsNone(audit.age_text(None))

    def test_fills_only_empty_fields(self):
        book = {}
        puestos = audit.apply_ficha(book, self.record(edad={'min': 12, 'max': None}, pvp_centimos=2095))
        self.assertEqual(puestos, ['edad', 'pvp'])
        self.assertEqual(book, {'edad_recomendada': 'A partir de 12 años', 'fuente_edad_url': 'https://www.amazon.es/dp/8498382378',
                                'pvp_centimos': 2095, 'pvp_fecha_verificacion': '2026-12-21'})
        kept = {'edad_recomendada': 'Desde 10 años', 'pvp_centimos': 1990}
        self.assertEqual(audit.apply_ficha(kept, self.record(edad={'min': 12, 'max': None}, pvp_centimos=2095)), [])
        self.assertEqual(kept, {'edad_recomendada': 'Desde 10 años', 'pvp_centimos': 1990})

    def test_pages_saga_and_breadcrumb(self):
        book = {}
        record = self.record(paginas=256, saga={'nombre': ' Harry Potter ', 'numero': 1, 'total': 7},
                             migas=['Libros', 'Infantil', 'Fantasía'])
        self.assertEqual(audit.apply_ficha(book, record), ['paginas', 'saga'])
        self.assertEqual(book, {'numero_paginas': 256, 'saga_amazon': {'nombre': 'Harry Potter', 'numero': 1, 'total': 7}})
        self.assertEqual(record['categorias_amazon'], ['Infantil > Fantasía'])
        kept = {'numero_paginas': 300, 'categorias_amazon': ['Juvenil']}
        record = self.record(paginas=256, migas=['Libros', 'Infantil'])
        self.assertEqual(audit.apply_ficha(kept, record), [])
        self.assertNotIn('categorias_amazon', record)

    def test_rejects_bad_saga(self):
        self.assertIsNone(audit.saga_ficha({'nombre': 'X', 'numero': 3, 'total': 2}))
        self.assertIsNone(audit.saga_ficha({'nombre': '', 'numero': 1}))
        self.assertEqual(audit.saga_ficha({'nombre': 'X', 'numero': 2}), {'nombre': 'X', 'numero': 2})
        self.assertIsNone(audit.ruta_migas(['Libros']))

    def test_ignores_failed_records(self):
        book = {}
        self.assertEqual(audit.apply_ficha(book, {'estado': 'otra_obra', 'asin': 'X', 'fecha': 'd', 'ficha': {'pvp_centimos': 2095}}), [])
        self.assertEqual(book, {})




class LectorSinScroll(unittest.TestCase):
    """La ficha recién cargada ya trae todo en el HTML (docs/decisiones/0011-amazon-fuentes-edge.md): el lector la mira
    y mueve el ratón, pero no hace scroll."""

    def test_mirar_no_scroll(self):
        import amazon_edge
        lector = amazon_edge.Lector.__new__(amazon_edge.Lector)
        enviados = []
        lector.send = lambda method, params=None: enviados.append((params or {}).get('type'))
        with mock.patch.object(amazon_edge.time, 'sleep'):
            lector.mirar()
        self.assertTrue(enviados)
        self.assertNotIn('mouseWheel', enviados)
        self.assertFalse(hasattr(amazon_edge.Lector, 'humano'))


class LectorAbrirTest(unittest.TestCase):
    """22/12: un timeout de websocket al abrir mató el bucle del lector de listados; ahora sale como OSError."""

    def test_fallo_no_oserror_al_abrir_sale_como_oserror_y_cierra_la_pestana(self):
        import types
        import amazon_edge
        # CI no instala websocket-client (solo lo usa el lector local): módulo falso con lo que toca abrir().
        websocket = types.ModuleType('websocket')
        websocket.WebSocketTimeoutException = type('WebSocketTimeoutException', (Exception,), {})
        websocket.create_connection = lambda *a, **k: None
        llamadas = []

        def falso_json(path, method='GET'):
            llamadas.append(path)
            return {'id': 'T1', 'webSocketDebuggerUrl': 'ws://127.0.0.1:1/x'}

        lector = amazon_edge.Lector()
        with mock.patch.dict(sys.modules, {'websocket': websocket}), \
                mock.patch.object(amazon_edge, 'lanzar_edge'), mock.patch.object(amazon_edge, '_json', falso_json), \
                mock.patch.object(websocket, 'create_connection', side_effect=websocket.WebSocketTimeoutException('lento')):
            with self.assertRaises(OSError):
                lector.abrir()
        self.assertIsNone(lector.ws)
        self.assertIsNone(lector.tab)
        self.assertIn('/json/close/T1', llamadas)


class EdgeColgadoTest(unittest.TestCase):
    """22/12: Edge con el puerto abierto y sin responder; cada arranque se entregaba a la instancia colgada."""

    def test_apagado_cierra_el_perfil_antes_de_lanzar_y_vivo_no(self):
        import amazon_edge
        with mock.patch.object(amazon_edge, 'estado_edge', return_value='apagado'), \
                mock.patch.object(amazon_edge, 'edge_vivo', return_value=True), \
                mock.patch.object(amazon_edge, 'marcar_blancas_de_arranque'), \
                mock.patch.object(amazon_edge, 'cerrar_perfil_colgado') as cerrar, \
                mock.patch.object(amazon_edge.subprocess, 'Popen'), mock.patch.object(amazon_edge.time, 'sleep'):
            amazon_edge.lanzar_edge()
        cerrar.assert_called_once()
        with mock.patch.object(amazon_edge, 'estado_edge', return_value='vivo'), \
                mock.patch.object(amazon_edge, 'cerrar_perfil_colgado') as cerrar:
            amazon_edge.lanzar_edge()
        cerrar.assert_not_called()

    def test_ocupado_que_vuelve_a_contestar_no_se_mata(self):
        """23/12: con 4 pestañas cargando /json/version tardaba >10 s y el Edge se mataba y salía en primer plano."""
        import amazon_edge
        with mock.patch.object(amazon_edge, 'estado_edge', side_effect=['ocupado', 'ocupado', 'vivo']), \
                mock.patch.object(amazon_edge, 'cerrar_perfil_colgado') as cerrar, \
                mock.patch.object(amazon_edge.subprocess, 'Popen') as popen, \
                mock.patch.object(amazon_edge.time, 'sleep'):
            amazon_edge.lanzar_edge()
        cerrar.assert_not_called()
        popen.assert_not_called()

    def test_ocupado_mas_alla_del_plazo_es_cuelgue(self):
        import amazon_edge
        reloj = iter(range(0, 10000, 30))
        with mock.patch.object(amazon_edge, 'estado_edge', return_value='ocupado'), \
                mock.patch.object(amazon_edge, 'edge_vivo', return_value=True), \
                mock.patch.object(amazon_edge, 'marcar_blancas_de_arranque'), \
                mock.patch.object(amazon_edge, 'cerrar_perfil_colgado') as cerrar, \
                mock.patch.object(amazon_edge.subprocess, 'Popen') as popen, \
                mock.patch.object(amazon_edge.time, 'time', side_effect=lambda: next(reloj)), \
                mock.patch.object(amazon_edge.time, 'sleep'):
            amazon_edge.lanzar_edge()
        cerrar.assert_called_once()
        popen.assert_called_once()

    def test_estado_distingue_ocupado_de_apagado(self):
        import socket
        from urllib.error import URLError
        import amazon_edge
        casos = [(socket.timeout('t'), 'ocupado'), (URLError(socket.timeout('t')), 'ocupado'),
                 (URLError(ConnectionRefusedError()), 'apagado'), (ConnectionRefusedError(), 'apagado')]
        for exc, esperado in casos:
            with mock.patch.object(amazon_edge, '_json', side_effect=exc):
                self.assertEqual(amazon_edge.estado_edge(), esperado, repr(exc))
        with mock.patch.object(amazon_edge, '_json', return_value={}):
            self.assertEqual(amazon_edge.estado_edge(), 'vivo')

    def test_lanza_sin_aviso_de_restaurar_y_con_las_opciones_del_que_lo_usa(self):
        import amazon_edge
        with mock.patch.object(amazon_edge, 'EXTRA_FLAGS', ['--mute-audio']):
            args = amazon_edge.argumentos_edge()
        for opcion in ('--hide-crash-restore-bubble', '--disable-session-crashed-bubble', '--start-minimized',
                       '--mute-audio'):
            self.assertIn(opcion, args)
        self.assertEqual(args[-1], 'about:blank')

    def test_el_filtro_toma_el_perfil_exacto_con_o_sin_comillas(self):
        import re
        import amazon_edge
        with mock.patch.object(amazon_edge, 'PERFIL', Path(r'C:\Users\x\AppData\Local\edge-amazon')):
            patron = re.search(r"-match '(.+)' \}", amazon_edge.procesos_del_perfil()).group(1)
        si = [r'msedge.exe --user-data-dir=C:\Users\x\AppData\Local\edge-amazon --no-first-run',
              r'msedge.exe --type=renderer --user-data-dir="C:\Users\x\AppData\Local\edge-amazon" --js-flags',
              r'msedge.exe --user-data-dir=C:\Users\x\AppData\Local\edge-amazon']
        no = [r'msedge.exe --user-data-dir=C:\Users\x\AppData\Local\edge-amazon-listados --no-first-run',
              r'msedge.exe --user-data-dir="C:\Users\x\AppData\Local\edge-amazon-lector" --gpu']
        self.assertTrue(all(re.search(patron, c) for c in si))
        self.assertFalse(any(re.search(patron, c) for c in no))


if __name__ == '__main__':
    unittest.main()
