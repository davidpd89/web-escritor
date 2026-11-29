import io
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import modelo_gratis as mg  # noqa: E402

ENTORNO = {'CLOUDFLARE_ACCOUNT_ID': 'a' * 32, 'CLOUDFLARE_API_TOKEN': 'secreto-de-prueba'}


def respuesta(cuerpo):
    return io.BytesIO(cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode())


def chat(texto):
    return respuesta({'choices': [{'message': {'content': texto}}]})


class ModeloGratisTests(unittest.TestCase):
    def preguntar(self, *salidas, **k):
        with mock.patch.dict(os.environ, ENTORNO), mock.patch.object(mg.urllib.request, 'urlopen', side_effect=salidas) as u:
            try:
                return mg.preguntar([], **k), u
            except mg.ModeloNoDisponible as e:
                return e, u

    def test_200_ok_sin_json_no_es_una_respuesta(self):   # GitHub Models retirado
        r, u = self.preguntar(respuesta(b'OK\r\n'), respuesta(b'OK\r\n'))
        self.assertIsInstance(r, mg.ModeloNoDisponible)
        self.assertEqual(u.call_count, 2)

    def test_cupo_agotado_y_respuesta_invalida_pasan_al_segundo(self):
        http = urllib.error.HTTPError('u', 429, 'x', {}, io.BytesIO(b'cupo'))
        for malo in (http, TimeoutError(), ConnectionResetError(), mg.http.client.IncompleteRead(b''), chat(''), chat('sin json'),
                     respuesta([]), respuesta({'choices': []})):
            (modelo, datos), _ = self.preguntar(malo, chat('```json\n{"a": 1}\n```'), validar=mg.objeto_json)
            self.assertEqual((modelo, datos), (mg.MODELOS[1], {'a': 1}))

    def test_sin_credenciales_o_cuenta_rara_no_hay_peticion(self):
        for cambio in ({'CLOUDFLARE_API_TOKEN': ''}, {'CLOUDFLARE_ACCOUNT_ID': ''}, {'CLOUDFLARE_ACCOUNT_ID': '../x'}):
            with mock.patch.dict(os.environ, {**ENTORNO, **cambio}), mock.patch.object(mg.urllib.request, 'urlopen') as u:
                with self.assertRaises(mg.ModeloNoDisponible):
                    mg.preguntar([])
                u.assert_not_called()

    def test_el_token_no_sale_en_los_errores(self):
        r, _ = self.preguntar(respuesta(b'x'), respuesta(b'x'))
        self.assertNotIn('secreto-de-prueba', str(r))


if __name__ == '__main__':
    unittest.main()
