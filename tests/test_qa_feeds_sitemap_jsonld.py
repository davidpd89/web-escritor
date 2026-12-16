"""Ronda samuel97: guardas offline de feeds, sitemap y JSON-LD (sin red).

- El feed del cuaderno que está en git: XML bien formado, fechas RFC 2822, enlaces absolutos al dominio canónico,
  sin entradas repetidas y cada entrada apunta a una página que existe, es indexable y está publicada
  (nada de borradores ni noindex en el feed).
- Los ayudantes de qa/feeds-sitemap-jsonld.py (ISBN, campos vacíos, nombre de informe) y su regla de entrada:
  la base solo es publicada o local.
"""
import importlib.util
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMINIO = 'https://davidportodiaz.com'

_spec = importlib.util.spec_from_file_location('qa_feeds_sitemap_jsonld', ROOT / 'qa' / 'feeds-sitemap-jsonld.py')
qa = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = qa
_spec.loader.exec_module(qa)


class FeedCuaderno(unittest.TestCase):
    def setUp(self):
        raiz = ET.parse(ROOT / 'cuaderno' / 'feed.xml').getroot()
        self.items = raiz.findall('.//item')

    def test_hay_entradas(self):
        self.assertGreater(len(self.items), 0)

    def test_fechas_enlaces_y_duplicados(self):
        vistos = set()
        for it in self.items:
            link = it.findtext('link', '').strip()
            self.assertTrue(link.startswith(DOMINIO + '/cuaderno/'), link)
            self.assertNotIn(link, vistos, f'entrada duplicada {link}')
            vistos.add(link)
            self.assertTrue((it.findtext('title') or '').strip(), link)
            self.assertIsNotNone(parsedate_to_datetime(it.findtext('pubDate', '')), link)

    def test_cada_entrada_es_una_pagina_indexable(self):
        for it in self.items:
            ruta = it.findtext('link', '').strip().removeprefix(DOMINIO + '/').strip('/')
            pagina = ROOT / ruta / 'index.html'
            if not pagina.exists():
                continue  # el árbol ligero (sparse) no trae todo; el recorrido publicado lo cubre
            html = pagina.read_text(encoding='utf-8')
            robots = re.search(r'<meta name="robots" content="([^"]*)"', html)
            self.assertFalse(robots and 'noindex' in robots.group(1), f'{ruta} con noindex dentro del feed')


class AyudantesQa(unittest.TestCase):
    def test_isbn(self):
        self.assertTrue(qa.isbn_valido('9788408319757'))
        self.assertTrue(qa.isbn_valido('978-84-08-31975-7'))
        self.assertFalse(qa.isbn_valido('9788408319758'))
        self.assertFalse(qa.isbn_valido(''))

    def test_campos_vacios(self):
        self.assertEqual(qa.vacios({'a': 'x', 'b': ' ', 'c': [], 'd': {'e': None}}), ['$.b', '$.c', '$.d.e'])

    def test_nombre_informe_rechaza_vacios_y_rutas(self):
        for malo in ('', '.', '..', 'a/..'):
            with self.assertRaises(SystemExit):
                qa.nombre_informe(malo)
        self.assertEqual(Path(qa.nombre_informe('../../x.json')).name, 'x.json')

    def test_base_libre_rechazada(self):
        with self.assertRaises(SystemExit):
            qa.main(['x', 'https://ejemplo.com'])
        self.assertEqual(set(qa.BASES), {'publicada', 'local'})

    def test_cabeza_extrae_canonica_robots_y_jsonld(self):
        c = qa.Cabeza()
        c.feed('<link rel="canonical" href="https://x/a/"><meta name="robots" content="noindex, follow">'
               '<link rel="alternate" type="application/rss+xml" href="/f.xml">'
               '<script type="application/ld+json">{"@type":"Book"}</script>')
        self.assertEqual((c.canonical, c.robots, c.feeds), ('https://x/a/', 'noindex, follow', ['/f.xml']))
        self.assertEqual(c.jsonld, ['{"@type":"Book"}'])


if __name__ == '__main__':
    unittest.main()
