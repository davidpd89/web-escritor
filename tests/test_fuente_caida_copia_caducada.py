"""Fuente editorial caída (14/12/2026): con una copia caducada conocida se sirve esa copia, sin petición extra.

Antes un 503/429/corte de red en una fuente perdía el libro esa noche aunque la carga ya tuviera su página guardada.
La copia solo vale si es de menos de 30 días; robots, host no permitido, tamaño y presupuesto siguen fallando.
"""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_editorial_sources import STALE_MAX_SEGUNDOS, CachedHTTP, SourceError  # noqa: E402

URL = 'https://www.penguinlibros.com/es/libro-9780140328721'
DIA = 86400


def caida(codigo):
    return HTTPError(URL, codigo, 'caída', {}, io.BytesIO(b''))


class FuenteCaida(unittest.TestCase):
    def http(self, tmp, edad, **kw):
        ahora = 10_000_000.0
        http = CachedHTTP(Path(tmp), ['www.penguinlibros.com'], delay=0, now=lambda: ahora, **kw)
        clave = hashlib.sha256(URL.encode()).hexdigest()
        (Path(tmp) / (clave + '.body')).write_bytes(b'copia')
        (Path(tmp) / (clave + '.json')).write_text(json.dumps({'url': URL, 'retrieved_at': ahora - edad}), encoding='utf-8')
        return http

    def test_una_caida_sirve_la_copia_caducada_sin_peticion_extra(self):
        fallos = [caida(503), caida(429), caida(500), URLError('sin red'), TimeoutError(), ConnectionResetError()]
        for fallo in fallos:
            with self.subTest(fallo=repr(fallo)), tempfile.TemporaryDirectory() as tmp:
                http = self.http(tmp, 3 * DIA)
                with mock.patch.object(http.opener, 'open', side_effect=fallo) as abrir:
                    self.assertEqual(http.get(URL, robots=False), b'copia')
                    self.assertEqual(abrir.call_count, 1)
                self.assertEqual((http.requests, http.stale), (1, 1))

    def test_sin_copia_o_con_copia_demasiado_vieja_el_error_es_el_de_siempre(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = CachedHTTP(Path(tmp), ['www.penguinlibros.com'], delay=0)
            with mock.patch.object(http.opener, 'open', side_effect=caida(503)), self.assertRaises(HTTPError):
                http.get(URL, robots=False)
        with tempfile.TemporaryDirectory() as tmp:
            http = self.http(tmp, STALE_MAX_SEGUNDOS + DIA)
            with mock.patch.object(http.opener, 'open', side_effect=caida(503)), self.assertRaises(HTTPError):
                http.get(URL, robots=False)
            self.assertEqual(http.stale, 0)

    def test_lo_que_no_es_una_caida_no_se_tapa_con_la_copia(self):
        for fallo in (caida(404), caida(403), caida(410), SourceError('Respuesta editorial demasiado grande')):
            with self.subTest(fallo=repr(fallo)), tempfile.TemporaryDirectory() as tmp:
                http = self.http(tmp, 3 * DIA)
                with mock.patch.object(http.opener, 'open', side_effect=fallo), self.assertRaises((HTTPError, SourceError)):
                    http.get(URL, robots=False)
                self.assertEqual(http.stale, 0)

    def test_presupuesto_agotado_sigue_fallando_aunque_haya_copia(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = self.http(tmp, 3 * DIA, budget=0)
            with self.assertRaises(SourceError):
                http.get(URL, robots=False)

    def test_copia_con_metadatos_rotos_no_sirve_de_respaldo(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = self.http(tmp, 3 * DIA)
            (Path(tmp) / (hashlib.sha256(URL.encode()).hexdigest() + '.json')).write_text('{"retrieved_at":', encoding='utf-8')
            with mock.patch.object(http.opener, 'open', side_effect=caida(503)), self.assertRaises(HTTPError):
                http.get(URL, robots=False)

    def test_robots_caido_usa_su_copia_y_no_bloquea_la_fuente(self):
        with tempfile.TemporaryDirectory() as tmp:
            http = self.http(tmp, 40 * DIA)  # la ficha caducó hace tiempo: no hay respaldo para ella
            robots = 'https://www.penguinlibros.com/robots.txt'
            clave = hashlib.sha256(robots.encode()).hexdigest()
            (Path(tmp) / (clave + '.body')).write_bytes(b'User-agent: *\nAllow: /\n')
            (Path(tmp) / (clave + '.json')).write_text(json.dumps({'url': robots, 'retrieved_at': 10_000_000.0 - 2 * DIA}), encoding='utf-8')
            with mock.patch.object(http.opener, 'open', side_effect=caida(503)), self.assertRaises(HTTPError):
                http.get(URL)  # robots servido de copia; la ficha sigue sin copia válida
            self.assertEqual(http.stale, 1)


if __name__ == '__main__':
    unittest.main()
