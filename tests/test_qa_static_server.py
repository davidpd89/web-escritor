"""El servidor estático de QA sirve las portadas del almacén y los workflows lo usan."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import qa_static_server as server  # noqa: E402


class StoreBytes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        (self.root / 'data/reading-covers-store.json').write_text(json.dumps({
            'base_url': 'https://example.github.io/portadas', 'archivos': ['isbn-1.webp'],
            'sha256': {'isbn-1.webp': 'a' * 64}}), encoding='utf-8')
        self.served = self.root / 'dist'
        (self.served / 'assets/reading-covers').mkdir(parents=True)
        server.CACHE = self.root / 'cache'
        self.urls = []

    def tearDown(self):
        self.tmp.cleanup()

    def get(self, url):
        self.urls.append(url)
        return b'IMG'

    def test_portada_del_almacen_se_sirve_y_se_cachea(self):
        for _ in range(2):
            self.assertEqual(server.store_bytes('/assets/reading-covers/isbn-1.webp', self.served, self.root, get=self.get), b'IMG')
        self.assertEqual(self.urls, ['https://example.github.io/portadas/isbn-1.webp'])

    def test_disco_y_ajenas_no_pasan_por_el_almacen(self):
        (self.served / 'assets/reading-covers/isbn-1.webp').write_bytes(b'LOCAL')
        self.assertIsNone(server.store_bytes('/assets/reading-covers/isbn-1.webp', self.served, self.root, get=self.get))
        self.assertIsNone(server.store_bytes('/assets/reading-covers/otra.webp', self.served, self.root, get=self.get))
        self.assertIsNone(server.store_bytes('/assets/otra/isbn-1.webp', self.served, self.root, get=self.get))
        self.assertEqual(self.urls, [])

    def test_rutas_y_tipos_no_imagen_se_rechazan_aunque_esten_en_el_manifiesto(self):
        data = json.loads((self.root / 'data/reading-covers-store.json').read_text(encoding='utf-8'))
        data['archivos'] += ['../x.webp', 'sub/isbn-1.webp', 'pagina.html']
        (self.root / 'data/reading-covers-store.json').write_text(json.dumps(data), encoding='utf-8')
        for path in ('/assets/reading-covers/../x.webp', '/assets/reading-covers/sub/isbn-1.webp', '/assets/reading-covers/pagina.html'):
            self.assertIsNone(server.store_bytes(path, self.served, self.root, get=self.get), path)
        self.assertEqual(self.urls, [])


    def test_el_servidor_responde_la_portada_como_imagen_y_lo_demas_como_siempre(self):
        import functools
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        from unittest.mock import patch
        (self.served / 'index.html').write_text('hola', encoding='utf-8')
        handler = functools.partial(server.Handler, directory=str(self.served))
        real = server.store_file
        with patch.object(server, 'store_file', lambda p, s, *a, **k: real(p, s, self.root, get=self.get)), \
                ThreadingHTTPServer(('127.0.0.1', 0), handler) as httpd:
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f'http://127.0.0.1:{httpd.server_address[1]}'
            with urllib.request.urlopen(base + '/assets/reading-covers/isbn-1.webp?v=1') as r:
                self.assertEqual((r.read(), r.headers['Content-Type'], r.headers['X-Content-Type-Options']),
                                 (b'IMG', 'image/webp', 'nosniff'))
            with urllib.request.urlopen(base + '/index.html') as r:
                self.assertEqual(r.read(), b'hola')
            with self.assertRaises(urllib.error.HTTPError) as missing:
                urllib.request.urlopen(base + '/assets/reading-covers/otra.webp')
            self.assertEqual(missing.exception.code, 404)
            httpd.shutdown()


class Reintentos(unittest.TestCase):
    """Un 429/503 de Pages no es una portada que falte: se reintenta respetando Retry-After."""

    def opener(self, respuestas):
        import email.message
        import io
        import urllib.error

        def abrir(url, timeout):
            r = respuestas.pop(0)
            if isinstance(r, int):
                h = email.message.Message()
                if r == 429:
                    h['Retry-After'] = '7'
                raise urllib.error.HTTPError(url, r, 'x', h, io.BytesIO())
            return io.BytesIO(r)
        return abrir

    def test_429_y_503_se_reintentan_con_retry_after_o_exponencial(self):
        esperas = []
        datos = server._get('https://x/a.webp', opener=self.opener([429, 503, 503, b'IMG']), sleep=esperas.append)
        self.assertEqual((datos, esperas), (b'IMG', [7.0, 2.0, 4.0]))

    def test_404_no_se_reintenta(self):
        import urllib.error
        esperas = []
        with self.assertRaises(urllib.error.HTTPError):
            server._get('https://x/a.webp', opener=self.opener([404, b'IMG']), sleep=esperas.append)
        self.assertEqual(esperas, [])

    def test_tope_opcional_por_entorno(self):
        import urllib.error
        from unittest.mock import patch
        with patch.object(server, 'MAX_INTENTOS', 2), self.assertRaises(urllib.error.HTTPError):
            server._get('https://x/a.webp', opener=self.opener([503, 503, b'IMG']), sleep=lambda s: None)


class Workflows(unittest.TestCase):
    def test_ningun_workflow_usa_http_server_plano(self):
        plain = re.compile(r'python3? -m http\.server')
        bad = [p.name for p in (ROOT / '.github/workflows').glob('*.yml') if plain.search(p.read_text(encoding='utf-8'))]
        self.assertEqual(bad, [], 'usar scripts/qa_static_server.py: sin él las portadas del almacén dan 404')


if __name__ == '__main__':
    unittest.main()
