"""Paridad de scripts/html_eventos.py con html.parser.HTMLParser: mismos eventos, orden y getpos()."""
import os
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser as Real
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import html_eventos  # noqa: E402

RELLENO = '<p>' + 'relleno ' * 400 + '</p>\n'   # por encima de MIN_CHARS
CASOS = [
    '<!DOCTYPE html><html lang="es"><head><title>T &amp; t</title></head><body>\n<p class=a>x &copy; y &#233; &#xE9;</p>',
    '<script>if (a < b && c > d) { document.write("</div>"); }</script><style>p>a{}</style>',
    '<!-- comentario --><?php pi ?><![CDATA[ x ]]><!ELEMENT x>',
    '<img src="/a.jpg" alt="b"/><br><input disabled>',
    'texto final con entidad a medias &am',
    'etiqueta sin cerrar al final <a href="/x"',
    '<textarea><b>no es etiqueta</b></textarea><title>a<b>c</title>',
    '\r\n<p>líneas\r\nWindows</p>\n\n<div\n  data-x="1"\n>z</div>',
]


def registrador(base):
    class R(base):
        def __init__(self, **kw):
            super().__init__(**kw)
            self.log = []

        def handle_starttag(self, tag, attrs):
            self.log.append(('s', tag, attrs, self.getpos()))

        def handle_endtag(self, tag):
            self.log.append(('e', tag, self.getpos()))

        def handle_data(self, data):
            self.log.append(('d', data, self.getpos()))

        def handle_comment(self, data):
            self.log.append(('c', data, self.getpos()))

        def handle_decl(self, decl):
            self.log.append(('D', decl, self.getpos()))

        def handle_pi(self, data):
            self.log.append(('p', data, self.getpos()))

        def unknown_decl(self, data):
            self.log.append(('u', data, self.getpos()))

        def handle_charref(self, name):
            self.log.append(('#', name, self.getpos()))

        def handle_entityref(self, name):
            self.log.append(('&', name, self.getpos()))
    return R


def correr(cls, texto, convert):
    p = cls(convert_charrefs=convert)
    p.feed(texto)
    antes = list(p.log)
    p.close()
    return antes, p.log, p.getpos()


class Paridad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = mock.patch.dict(os.environ, {html_eventos.ENV: self.tmp.name})
        self.env.start()
        self.addCleanup(self.env.stop)

    def comparar(self, texto, convert):
        esperado = correr(registrador(Real), texto, convert)
        for vuelta in ('fría', 'caliente'):
            with self.subTest(vuelta=vuelta, convert=convert, texto=texto[-60:]):
                self.assertEqual(correr(registrador(html_eventos.HTMLParser), texto, convert), esperado)

    def test_casos_limite(self):
        for caso in CASOS:
            for convert in (True, False):
                self.comparar(RELLENO + caso, convert)
        self.assertTrue(any(Path(self.tmp.name).rglob('*.z')), 'la caché no se usó')

    def test_paginas_reales(self):
        paginas = sorted(ROOT.glob('*.html')) + sorted((ROOT / 'textos').glob('**/*.html'))[:40]
        if not paginas:
            self.skipTest('sin páginas en este checkout')
        for p in paginas:
            self.comparar(p.read_text(encoding='utf-8'), True)

    def test_handle_startendtag_por_defecto_llama_a_start_y_end(self):
        class S(html_eventos.HTMLParser):
            def __init__(self):
                super().__init__()
                self.log = []

            def handle_starttag(self, tag, attrs):
                self.log.append(('s', tag))

            def handle_endtag(self, tag):
                self.log.append(('e', tag))
        texto = RELLENO + '<br/><img src=x />'
        for _ in range(2):
            p = S()
            p.feed(texto)
            p.close()
            self.assertEqual(p.log[-4:], [('s', 'br'), ('e', 'br'), ('s', 'img'), ('e', 'img')])

    def test_sin_variable_no_escribe_cache(self):
        self.env.stop()
        with mock.patch.dict(os.environ, {html_eventos.ENV: ''}):
            esperado = correr(registrador(Real), RELLENO + CASOS[0], True)
            self.assertEqual(correr(registrador(html_eventos.HTMLParser), RELLENO + CASOS[0], True), esperado)
        self.env.start()
        self.assertFalse(any(Path(self.tmp.name).rglob('*.z')))

    def test_subclase_fuera_de_contrato_tokeniza_de_verdad(self):
        class F(html_eventos.HTMLParser):
            def __init__(self):
                super().__init__()
                self.textos = []

            def handle_starttag(self, tag, attrs):
                self.textos.append(self.get_starttag_text())

            def get_starttag_text(self):
                return super().get_starttag_text()
        p = F()
        p.feed(RELLENO + '<a  href="/x">y</a>')
        p.close()
        self.assertEqual(p.textos[-1], '<a  href="/x">')
        self.assertFalse(any(Path(self.tmp.name).rglob('*.z')))

    def test_cache_corrupta_se_reescribe(self):
        texto = RELLENO + CASOS[1]
        esperado = correr(registrador(Real), texto, True)
        correr(registrador(html_eventos.HTMLParser), texto, True)
        for z in Path(self.tmp.name).rglob('*.z'):
            z.write_bytes(b'basura')
        self.assertEqual(correr(registrador(html_eventos.HTMLParser), texto, True), esperado)

    def test_cache_sin_marca_de_cierre_tokeniza_de_verdad(self):
        texto = RELLENO + CASOS[0]
        esperado = correr(registrador(Real), texto, True)
        sin_cierre = [e for e in html_eventos.tokenizar(texto, True) if e[0] != html_eventos._CLOSE]
        with mock.patch.object(html_eventos, 'eventos', return_value=sin_cierre):
            self.assertEqual(correr(registrador(html_eventos.HTMLParser), texto, True), esperado)


class Trinquete(unittest.TestCase):
    def test_los_contratos_usan_el_parser_con_cache(self):
        """Clase, no lista: ningún test importa el HTMLParser de la biblioteca (salvo esta prueba de paridad)."""
        a_pelo = [p.name for p in sorted((ROOT / 'tests').glob('test*.py'))
                  if p.name != Path(__file__).name
                  and re.search(r'^\s*from html\.parser import HTMLParser\b', p.read_text(encoding='utf-8'), re.M)]
        self.assertEqual(a_pelo, [], 'usar `from html_eventos import HTMLParser`')

    def test_ningun_contrato_usa_lo_que_la_cache_no_reproduce(self):
        fuera = re.compile(r'\b(?:' + '|'.join(html_eventos._FUERA_DE_CONTRATO) + r')\b')
        usan = [p.name for p in sorted((ROOT / 'tests').glob('test*.py'))
                if p.name != Path(__file__).name and 'html_eventos' in (t := p.read_text(encoding='utf-8'))
                and fuera.search(t)]
        self.assertEqual(usan, [])


if __name__ == '__main__':
    unittest.main()
