"""El atajo de is_noindex da lo mismo que analizar la página entera."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pagefind_builder_rapido', ROOT / 'scripts/build-pagefind-index.py')
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)


def completo(texto):
    parser = builder.RobotsMetaParser()
    parser.feed(texto)
    return parser.noindex


class NoindexRapidoTests(unittest.TestCase):
    def test_equivale_al_analisis_completo(self):
        for valor in ('noindex', 'NOINDEX, follow', 'index,&#110;oindex', '&#x6e;oindex', 'no&#105;ndex', 'n&#111oindex',
                      'noindex&comma; follow', 'index, follow', 'noindexar', '', '&amp;#110;oindex', 'NO&#73;NDEX'):
            for nombre in ('robots', 'Googlebot', 'bingbot', 'description', '&#114;obots'):
                for q in ('"', "'"):
                    texto = f'<html><head><META content={q}{valor}{q} name={q}{nombre}{q}></head><body>x</body></html>'
                    with self.subTest(texto):
                        self.assertEqual(builder.is_noindex(texto), completo(texto))

    def test_una_pagina_sin_la_palabra_no_se_analiza(self):
        with patch.object(builder, 'RobotsMetaParser', side_effect=AssertionError('se analizó la página')):
            self.assertFalse(builder.is_noindex('<meta name="robots" content="index, follow"><p>a &amp; b</p>'))

    def test_la_palabra_en_el_cuerpo_no_excluye(self):
        self.assertFalse(builder.is_noindex('<meta name="robots" content="index"><p>qué es noindex</p>'))


if __name__ == '__main__':
    unittest.main()
