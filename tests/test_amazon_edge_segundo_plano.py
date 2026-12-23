"""amazon_edge: pestañas en segundo plano y limpieza de about:blank sin red (CDP simulado)."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_edge  # noqa: E402


class WsFalso:
    def __init__(self, enviados, fallar=False):
        self.enviados, self.fallar, self.cola = enviados, fallar, []

    def send(self, texto):
        msg = json.loads(texto)
        self.enviados.append(msg)
        self.cola.append(json.dumps({'id': msg['id'], 'result': {'targetId': 'T1'}}))

    def recv(self):
        return self.cola.pop(0)

    def close(self):
        pass


class SegundoPlano(unittest.TestCase):
    def setUp(self):
        amazon_edge._PROPIAS.clear()
        amazon_edge._BLANCAS_VISTAS.clear()

    def test_create_target_en_segundo_plano(self):
        enviados = []
        ws_mod = mock.MagicMock()
        ws_mod.create_connection.side_effect = lambda *a, **k: WsFalso(enviados)

        def json_falso(path, method='GET'):
            if path == '/json/version':
                return {'webSocketDebuggerUrl': 'ws://x/browser'}
            if path == '/json/list':
                return [{'id': 'T1', 'webSocketDebuggerUrl': 'ws://x/T1'}]
            raise AssertionError(path)
        with mock.patch.dict(sys.modules, {'websocket': ws_mod}), mock.patch.object(amazon_edge, '_json', json_falso):
            tab = amazon_edge.crear_pestana_fondo()
        self.assertEqual(tab['id'], 'T1')
        self.assertEqual(enviados[0]['method'], 'Target.createTarget')
        self.assertIs(enviados[0]['params']['background'], True)

    def test_si_falla_cae_a_json_new(self):
        ws_mod = mock.MagicMock()
        ws_mod.create_connection.side_effect = OSError('no')
        llamadas = []

        def json_falso(path, method='GET'):
            llamadas.append(path)
            if path == '/json/version':
                return {'webSocketDebuggerUrl': 'ws://x/browser'}
            return {'id': 'N', 'webSocketDebuggerUrl': 'ws://x/N'}
        with mock.patch.dict(sys.modules, {'websocket': ws_mod}), mock.patch.object(amazon_edge, '_json', json_falso):
            self.assertEqual(amazon_edge.crear_pestana_fondo()['id'], 'N')
        self.assertIn('/json/new?about:blank', llamadas)

    def test_limpia_blancas_viejas_y_respeta_propias_y_amazon(self):
        lista = [{'id': 'vieja', 'type': 'page', 'url': 'about:blank'},
                 {'id': 'propia', 'type': 'page', 'url': 'about:blank'},
                 {'id': 'amz', 'type': 'page', 'url': 'https://www.amazon.es/dp/1'}]
        cerradas = []

        def json_falso(path, method='GET'):
            if path == '/json/list':
                return lista
            cerradas.append(path)
            return {}
        amazon_edge._PROPIAS.add('propia')
        with mock.patch.object(amazon_edge, '_json', json_falso):
            self.assertEqual(amazon_edge.limpiar_blancas(ahora=1000), [])  # primera vez vista: aún no
            self.assertEqual(amazon_edge.limpiar_blancas(ahora=1020), [])  # 20 s
            self.assertEqual(amazon_edge.limpiar_blancas(ahora=1031), ['vieja'])
        self.assertEqual(cerradas, ['/json/close/vieja'])


if __name__ == '__main__':
    unittest.main()
