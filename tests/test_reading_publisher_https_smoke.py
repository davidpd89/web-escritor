"""Ningún enlace de una ficha de editorial se publica en http:// (contenido mixto).

02/01/2027 (run 53290187877, #3742): rayo-verde-editorial guardó «manuscritos.url» = http://www.rayoverde.es/contacto/
y check-public-html-safety dejó main en rojo. El builder sube a https lo ya guardado; este contrato recorre las fichas
reales de data/reading-publisher-texts tal como las carga el builder, así que vale también para lo que guarde un bucle
atrasado.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASOS = ('rayo-verde-editorial',)


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load('builder_publisher_https', 'scripts/build-reading-catalogue.py')


def enlaces(t):
    yield from (f['url'] for f in t.get('fuentes') or [])
    if isinstance(t.get('manuscritos'), dict):
        yield t['manuscritos']['url']


class FichasDeEditorialEnHttps(unittest.TestCase):
    def test_a_https_sube_solo_el_esquema(self):
        self.assertEqual(builder.a_https(' HTTP://www.rayoverde.es/contacto/'), 'https://www.rayoverde.es/contacto/')
        self.assertEqual(builder.a_https('https://x.es/http://y'), 'https://x.es/http://y')

    def test_ninguna_ficha_cargada_enlaza_en_http(self):
        textos = builder.load_publisher_texts(ROOT)
        malos = sorted(slug for slug, t in textos.items() if any(not u.startswith('https://') for u in enlaces(t)))
        self.assertEqual(malos, [])
        for slug in CASOS:
            if slug in textos and 'manuscritos' in textos[slug]:
                self.assertTrue(textos[slug]['manuscritos']['url'].startswith('https://'), slug)


if __name__ == '__main__':
    unittest.main()
