#!/usr/bin/env python3
"""Huella de contenido de los assets del dist (ADR 0006): scripts/huella_assets.py."""
from __future__ import annotations

import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('huella_assets', ROOT / 'scripts' / 'huella_assets.py')
ha = importlib.util.module_from_spec(spec)
sys.modules['huella_assets'] = ha
spec.loader.exec_module(ha)


def h(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()[:ha.LARGO]


class HuellaAssets(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dist = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def w(self, rel: str, texto: str) -> Path:
        p = self.dist / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(texto.encode('utf-8'))
        return p

    def r(self, rel: str) -> str:
        return (self.dist / rel).read_bytes().decode('utf-8')

    def test_absoluta_y_relativa(self):
        self.w('css/site.css', 'body{}')
        self.w('index.html', '<link href="/css/site.css?v=7"><link href="css/site.css?v=7">')
        self.w('a/b.html', '<link href="../css/site.css?v=3">')
        ha.aplicar(self.dist)
        v = h(b'body{}')
        self.assertEqual(self.r('index.html'), f'<link href="/css/site.css?v={v}"><link href="css/site.css?v={v}">')
        self.assertEqual(self.r('a/b.html'), f'<link href="../css/site.css?v={v}">')

    def test_sprite_sin_version_la_recibe(self):
        self.w('assets/iconos.svg', '<svg/>')
        self.w('a/b.html', '<svg><use href="/assets/iconos.svg#i1"/></svg><svg><use xlink:href="../assets/iconos.svg?v=2#i2"/></svg>'
                           '<svg><use href="#local"/></svg><a href="/assets/iconos.svg#i1">x</a>')
        ha.aplicar(self.dist)
        v = h(b'<svg/>')
        esperado = (f'<svg><use href="/assets/iconos.svg?v={v}#i1"/></svg><svg><use xlink:href="../assets/iconos.svg?v={v}#i2"/></svg>'
                    '<svg><use href="#local"/></svg><a href="/assets/iconos.svg#i1">x</a>')
        self.assertEqual(self.r('a/b.html'), esperado)
        self.assertEqual(ha.aplicar(self.dist)['ficheros'], 0)

    def test_idempotente(self):
        self.w('css/site.css', 'body{}')
        self.w('js/app.js', 'x("/css/site.css?v=1")')
        self.w('index.html', '<script src="/js/app.js?v=2"></script>')
        ha.aplicar(self.dist)
        antes = {p: p.read_bytes() for p in self.dist.rglob('*') if p.is_file()}
        r = ha.aplicar(self.dist)
        despues = {p: p.read_bytes() for p in self.dist.rglob('*') if p.is_file()}
        self.assertEqual(antes, despues)
        self.assertEqual(r['ficheros'], 0)

    def test_transitiva_css_cambia_huella_del_js(self):
        self.w('css/site.css', 'body{}')
        self.w('js/app.js', 'x("/css/site.css?v=1")')
        self.w('index.html', '<script src="/js/app.js?v=2"></script>')
        ha.aplicar(self.dist)
        v1 = self.r('index.html')
        # mismo JS fuente, CSS distinto: la huella del JS debe cambiar
        self.w('css/site.css', 'body{color:red}')
        self.w('js/app.js', 'x("/css/site.css?v=1")')
        self.w('index.html', '<script src="/js/app.js?v=2"></script>')
        ha.aplicar(self.dist)
        self.assertNotEqual(v1, self.r('index.html'))
        js = self.r('js/app.js')
        self.assertIn(f'?v={h(b"body{color:red}")}', js)
        self.assertEqual(self.r('index.html'), f'<script src="/js/app.js?v={h(js.encode())}"></script>')

    def test_ciclo_es_error(self):
        self.w('a.js', 'x("/b.js?v=1")')
        self.w('b.js', 'x("/a.js?v=1")')
        self.w('index.html', '<link href="/c.css?v=1"><script src="/a.js?v=1"></script>')
        self.w('c.css', 'c{}')
        with self.assertRaises(ha.CicloError):
            ha.aplicar(self.dist)
        self.assertEqual(self.r('index.html'), '<link href="/c.css?v=1"><script src="/a.js?v=1"></script>')

    def test_externas_y_sin_resolver_quedan_igual(self):
        html = ('<script src="https://cdn.x.com/lib.js?v=3"></script><script src="//cdn.x.com/l.js?v=3"></script>'
                '<link href="/css/no-existe.css?v=4"><script>u=`/js/a.js?v=${V}`</script>')
        self.w('index.html', html)
        r = ha.aplicar(self.dist)
        self.assertEqual(self.r('index.html'), html)
        self.assertEqual(r['ficheros'], 0)
        self.assertGreaterEqual(r['sin_resolver'], 1)

    def test_nombre_suelto_no_se_adivina(self):
        # El navegador resuelve 'v1-shell.css' junto al fichero que lo cita; si no está ahí, no se toca.
        self.w('css/v1-shell.css', 'a{}')
        self.w('js/carga.js', 'f("v1-shell.css?v=23")')
        self.w('css/junto.js', 'f("v1-shell.css?v=3")')
        r = ha.aplicar(self.dist)
        self.assertIn('v1-shell.css?v=23', self.r('js/carga.js'))
        self.assertIn(f'v1-shell.css?v={h(b"a{}")}', self.r('css/junto.js'))
        self.assertEqual(r['sin_resolver'], 1)

    def test_no_captura_parciales(self):
        for nombre in ('niño.js', 'mi app.js', 'a.js'):
            self.w('js/' + nombre, 'x')
        fuente = 'a("/js/niño.js?v=1");b("/js/mi%20app.js?v=1");c(`/js/a.js?v=1${x}`);d("/js/a.js?v=1+2")'
        self.w('index.js', fuente)
        ha.aplicar(self.dist)
        self.assertEqual(self.r('index.js'), fuente)

    def test_conserva_finales_de_linea(self):
        self.w('css/site.css', 'body{}')
        self.w('index.html', '<link href="/css/site.css?v=7">\r\n<p>x</p>\r\n')
        ha.aplicar(self.dist)
        self.assertEqual(self.r('index.html'), f'<link href="/css/site.css?v={h(b"body{}")}">\r\n<p>x</p>\r\n')

    def test_dry_run_no_escribe(self):
        self.w('css/site.css', 'body{}')
        self.w('index.html', '<link href="/css/site.css?v=7">')
        r = ha.aplicar(self.dist, escribir=False)
        self.assertEqual(self.r('index.html'), '<link href="/css/site.css?v=7">')
        self.assertEqual(r['ficheros'], 1)

    def test_no_sale_del_dist(self):
        fuera = self.dist.parent / 'fuera-huella.css'
        self.w('index.html', '<link href="../fuera-huella.css?v=7">')
        try:
            fuera.write_text('x{}', encoding='utf-8')
            ha.aplicar(self.dist)
            self.assertEqual(self.r('index.html'), '<link href="../fuera-huella.css?v=7">')
        finally:
            fuera.unlink(missing_ok=True)


if __name__ == '__main__':
    unittest.main()
