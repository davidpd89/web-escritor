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

    def test_almacen_clonado_se_sirve_sin_red(self):
        # 03/12: esperar el Retry-After de Pages agotaba los 30 s de page.goto; con el clon no hay petición a Pages
        clon = self.root / 'clon'
        clon.mkdir()
        (clon / 'isbn-1.webp').write_bytes(b'CLON')
        import os
        import unittest.mock
        with unittest.mock.patch.dict(os.environ, {'QA_COVERS_DIRS': os.pathsep.join([str(self.root / 'nada'), str(clon)])}):
            self.assertEqual(server.store_bytes('/assets/reading-covers/isbn-1.webp', self.served, self.root, get=self.get), b'CLON')
        self.assertEqual(self.urls, [])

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
    """02/12/2026: Pages devolvía 429 a miles de portadas y el servidor lo convertía en 404 (QA roja sin fallo real)."""

    def abrir(self, respuestas):
        import io
        import urllib.error
        llamadas = []

        def abrir(url, timeout):
            llamadas.append(url)
            r = respuestas.pop(0)
            if isinstance(r, int):
                raise urllib.error.HTTPError(url, r, 'x', {'Retry-After': '7'} if r == 429 else {}, io.BytesIO())
            return io.BytesIO(r)
        return abrir, llamadas

    def test_429_espera_lo_que_pide_el_servicio_y_reintenta(self):
        abrir, llamadas = self.abrir([429, 503, b'IMG'])
        esperas = []
        self.assertEqual(server._get('u', abrir=abrir, dormir=esperas.append, reloj=lambda: 0, plazo=300), b'IMG')
        self.assertEqual((esperas, len(llamadas)), ([7.0, 2.0], 3))

    def test_404_real_no_se_reintenta(self):
        import urllib.error
        abrir, llamadas = self.abrir([404])
        with self.assertRaises(urllib.error.HTTPError):
            server._get('u', abrir=abrir, dormir=lambda s: None, reloj=lambda: 0, plazo=300)
        self.assertEqual(len(llamadas), 1)

    def test_el_plazo_corta_un_almacen_caido(self):
        import urllib.error
        abrir, _ = self.abrir([429] * 50)
        t = [0.0]

        def dormir(s):
            t[0] += s
        with self.assertRaises(urllib.error.HTTPError):
            server._get('u', abrir=abrir, dormir=dormir, reloj=lambda: t[0], plazo=20)
        self.assertLessEqual(t[0], 20)

    def test_retry_after_en_forma_de_fecha_http(self):
        import datetime
        import email.utils
        import urllib.error
        dentro = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=60)
        error = urllib.error.HTTPError('u', 429, 'x', {'Retry-After': email.utils.format_datetime(dentro, usegmt=True)}, None)
        self.assertTrue(50 <= server._espera(error, 0) <= 60)
        error = urllib.error.HTTPError('u', 429, 'x', {'Retry-After': 'mañana'}, None)
        self.assertEqual(server._espera(error, 0), 1.0)

    def test_cada_intento_bloquea_como_mucho_lo_que_queda_de_plazo(self):
        import io
        plazos = []

        def abrir(url, timeout):
            plazos.append(timeout)
            return io.BytesIO(b'IMG')
        server._get('u', abrir=abrir, dormir=lambda s: None, reloj=lambda: 0, plazo=5)
        server._get('u', abrir=abrir, dormir=lambda s: None, reloj=lambda: 0, plazo=0)
        self.assertEqual(plazos, [5, 30])

    def test_una_sola_descarga_por_portada_con_peticiones_simultaneas(self):
        import threading
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'data').mkdir()
        (root / 'data/reading-covers-store.json').write_text(json.dumps({
            'base_url': 'https://example.github.io/portadas', 'archivos': ['isbn-1.webp'],
            'sha256': {'isbn-1.webp': 'a' * 64}}), encoding='utf-8')
        (root / 'dist').mkdir()
        server.CACHE = root / 'cache'
        urls, listo = [], threading.Event()

        def get(url):
            urls.append(url)
            listo.wait(2)
            return b'IMG'
        hilos = [threading.Thread(target=server.store_bytes, args=('/assets/reading-covers/isbn-1.webp', root / 'dist', root), kwargs={'get': get}) for _ in range(5)]
        for h in hilos:
            h.start()
        listo.set()
        for h in hilos:
            h.join()
        self.assertEqual(len(urls), 1)
        self.assertEqual([x.name for x in server.CACHE.iterdir()], ['isbn-1.webp'])


class Workflows(unittest.TestCase):
    def test_todo_job_que_arranca_el_servidor_conserva_la_cache_de_portadas(self):
        import yaml
        falta = []
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for nombre, job in (yaml.safe_load(wf.read_text(encoding='utf-8')).get('jobs') or {}).items():
                con_cache = False
                for paso in job.get('steps') or []:
                    con_cache = con_cache or 'actions/portadas-qa' in str(paso.get('uses', ''))
                    if 'qa_static_server' in str(paso.get('run', '')) and not con_cache:
                        falta.append(f'{wf.name}:{nombre}')
        self.assertEqual(falta, [], 'añadir `- uses: ./.github/actions/portadas-qa` antes de arrancar el servidor: sin '
                                    'caché, cada job vuelve a pedir miles de portadas a Pages y recibe 429')

    def test_la_cache_de_portadas_tiene_clave_por_job(self):
        # Las cachés de Actions son inmutables: con una clave común solo persistiría el subconjunto del primer job.
        import yaml
        accion = yaml.safe_load((ROOT / '.github/actions/portadas-qa/action.yml').read_text(encoding='utf-8'))
        cache = next(p['with'] for p in accion['runs']['steps'] if 'actions/cache' in str(p.get('uses', '')))
        self.assertIn('github.workflow', cache['key'])
        self.assertIn('github.job', cache['key'])
        self.assertTrue(cache['restore-keys'].strip().splitlines()[0].startswith(cache['key'].rsplit('${{ hashFiles', 1)[0]))

    def test_cada_parte_de_una_matriz_guarda_su_propia_cache(self):
        # Las partes de una matriz comparten workflow y job: sin `parte` en la clave, la primera en guardar fijaba su
        # subconjunto de portadas y las demás volvían a pedir el resto a Pages en cada run (CodeRabbit, #1713).
        import yaml
        accion = yaml.safe_load((ROOT / '.github/actions/portadas-qa/action.yml').read_text(encoding='utf-8'))
        cache = next(p['with'] for p in accion['runs']['steps'] if 'actions/cache' in str(p.get('uses', '')))
        self.assertIn('inputs.parte', cache['key'])
        falta = []
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for nombre, job in (yaml.safe_load(wf.read_text(encoding='utf-8')).get('jobs') or {}).items():
                if not (job.get('strategy') or {}).get('matrix'):
                    continue
                for paso in job.get('steps') or []:
                    if 'actions/portadas-qa' in str(paso.get('uses', '')) and 'matrix.' not in str((paso.get('with') or {}).get('parte', '')):
                        falta.append(f'{wf.name}:{nombre}')
        self.assertEqual(falta, [], 'pasar `with: parte: ${{ matrix.<eje> }}` a portadas-qa en los jobs con matriz')

    def test_la_accion_clona_los_almacenes_antes_de_la_cache(self):
        import yaml
        accion = yaml.safe_load((ROOT / '.github/actions/portadas-qa/action.yml').read_text(encoding='utf-8'))
        pasos = [str(p.get('run', '')) + str(p.get('uses', '')) for p in accion['runs']['steps']]
        clon = next((i for i, p in enumerate(pasos) if 'qa_portadas_clonar.py' in p), None)
        cache = next((i for i, p in enumerate(pasos) if 'actions/cache' in p), None)
        self.assertIsNotNone(clon, 'falta el paso de clonado')
        self.assertIsNotNone(cache, 'falta el paso de caché')
        self.assertLess(clon, cache)

    def test_ningun_workflow_usa_http_server_plano(self):
        plain = re.compile(r'python3? -m http\.server')
        bad = [p.name for p in (ROOT / '.github/workflows').glob('*.yml') if plain.search(p.read_text(encoding='utf-8'))]
        self.assertEqual(bad, [], 'usar scripts/qa_static_server.py: sin él las portadas del almacén dan 404')


class CopiaPorEncima(unittest.TestCase):
    """QA_ENCIMA: la copia minificada se sirve en lugar del original, y lo que no está en ella sale del árbol."""

    def test_la_copia_tapa_al_original_y_lo_demas_sale_del_arbol(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock
        import qa_static_server as qa
        with tempfile.TemporaryDirectory() as raiz, tempfile.TemporaryDirectory() as copia:
            for base, texto in ((raiz, 'largo'), (copia, 'corto')):
                (Path(base) / 'assets').mkdir()
                (Path(base) / 'assets/a.js').write_text(texto, encoding='utf-8')
            (Path(raiz) / 'assets/b.js').write_text('b', encoding='utf-8')
            h = qa.Handler.__new__(qa.Handler)
            h.directory = raiz
            with mock.patch.dict(os.environ, {'QA_ENCIMA': copia}):
                self.assertEqual(Path(h.translate_path('/assets/a.js?v=1')).read_text(encoding='utf-8'), 'corto')
                self.assertEqual(Path(h.translate_path('/assets/b.js')).read_text(encoding='utf-8'), 'b')
            with mock.patch.dict(os.environ, {'QA_ENCIMA': ''}):
                self.assertEqual(Path(h.translate_path('/assets/a.js')).read_text(encoding='utf-8'), 'largo')


if __name__ == '__main__':
    unittest.main()
