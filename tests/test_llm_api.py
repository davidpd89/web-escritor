"""Textos por API (Gemini/Groq): ritmo del servicio, cupo diario y conversación por turnos sin red."""
from pathlib import Path
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('llm_api', RAIZ / 'scripts/llm_api.py')
llm = importlib.util.module_from_spec(spec)
sys.modules['llm_api'] = llm
spec.loader.exec_module(llm)


def ok(texto):
    return io.BytesIO(json.dumps({'choices': [{'message': {'content': texto}}]}).encode())


def http(code, cuerpo='', retry_after=None):
    cab = {'Retry-After': retry_after} if retry_after else {}
    return urllib.error.HTTPError('u', code, 'x', cab, io.BytesIO(cuerpo.encode()))


class Base(unittest.TestCase):
    def setUp(self):
        self.pausas = []
        parches = [mock.patch.dict('os.environ', {'GEMINI_API_KEY': 'k', 'GROQ_API_KEY': 'k'}),
                   mock.patch.object(llm.time, 'sleep', self.pausas.append)]
        for p in parches:
            p.start()
            self.addCleanup(p.stop)

    def urlopen(self, *respuestas):
        cola = list(respuestas)

        def abrir(req, timeout):
            self.peticiones.append(json.loads(req.data))
            r = cola.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        self.peticiones = []
        p = mock.patch.object(llm.urllib.request, 'urlopen', abrir)
        p.start()
        self.addCleanup(p.stop)


class Completar(Base):
    def test_respeta_retry_after(self):
        self.urlopen(http(429, retry_after='7'), ok('hola'))
        self.assertEqual(llm.completar('gemini', [{'role': 'user', 'content': 'x'}]), 'hola')
        self.assertEqual(self.pausas, [7])

    def test_retry_delay_de_gemini(self):
        self.urlopen(http(429, '{"retryDelay": "36.2s"}'), ok('hola'))
        llm.completar('gemini', [])
        self.assertEqual(self.pausas, [37])

    def test_cupo_diario_duerme_el_bucle(self):
        self.urlopen(http(429, retry_after='3600'))
        with self.assertRaises(llm.SinCupo) as cm:
            llm.completar('groq', [])
        self.assertEqual(cm.exception.segundos, 3600)

    def test_error_no_transitorio_no_reintenta(self):
        self.urlopen(http(400, 'mal'))
        with self.assertRaises(RuntimeError):
            llm.completar('gemini', [])
        self.assertEqual(self.pausas, [])

    def test_clave_o_modelo_malos_son_error_de_configuracion(self):
        for code in (401, 403, 404):
            self.urlopen(http(code, '{"code":"model_not_found"}'))
            with self.assertRaises(llm.ErrorConfiguracion):
                llm.completar('groq', [])
        self.assertEqual(self.pausas, [])

    def test_agota_los_reintentos(self):
        self.urlopen(*[http(503)] * (llm.REINTENTOS + 1))
        with self.assertRaises(RuntimeError):
            llm.completar('gemini', [])
        self.assertEqual(len(self.pausas), llm.REINTENTOS)


class Send(Base):
    def test_conversacion_por_turnos(self):
        self.urlopen(ok('borrador'), ok('corregido'))
        vistos = []

        def follow_up(resp, turno):
            vistos.append((turno, resp))
            return 'corrige' if turno == 1 else None
        send = llm.make_send('gemini')
        send('escribe', None, 5, follow_up)
        self.assertEqual(vistos, [(1, 'borrador'), (2, 'corregido')])
        self.assertEqual([m['role'] for m in self.peticiones[1]['messages']], ['user', 'assistant', 'user'])
        self.assertTrue(send.origen.startswith('gemini-api:'))

    def test_primera_respuesta_vacia_falla(self):
        self.urlopen(ok(''))
        with self.assertRaises(RuntimeError):
            llm.make_send('groq')('x', None, 1, lambda r, n: None)

    def test_proveedor_desconocido(self):
        with self.assertRaises(ValueError):
            llm.make_send('otro')


class ClaveTest(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.tmp = Path(self._d.name)

    def tearDown(self):
        self._d.cleanup()

    def test_checkout_principal_desde_un_worktree(self):
        principal = llm.checkout_principal()
        self.assertIsNotNone(principal)
        self.assertTrue((principal / '.git').exists())

    def test_clave_del_checkout_principal(self):
        (self.tmp / '.env.local').write_text('GROQ_API_KEY="abc"\n', encoding='utf-8')
        with mock.patch.dict('os.environ', {}, clear=True), \
                mock.patch.object(llm, 'checkout_principal', return_value=self.tmp), \
                mock.patch.object(llm, 'ROOT', self.tmp / 'no-existe'):
            self.assertEqual(llm.clave('GROQ_API_KEY'), 'abc')

    def test_sin_git_no_rompe(self):
        with mock.patch.object(llm.subprocess, 'run', side_effect=OSError):
            self.assertIsNone(llm.checkout_principal())


if __name__ == '__main__':
    unittest.main()
