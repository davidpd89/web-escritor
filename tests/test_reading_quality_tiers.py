"""Puerta de calidad A/B/C (solo informe): criterios acumulativos, sin que portada ni PVP cuenten."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_quality_tiers', ROOT / 'scripts/reading-quality-tiers.py')
tiers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tiers)

BOOK = {'titulo': 'T', 'autores': ['A'], 'editorial': 'E', 'idioma': 'es', 'formato_edicion': 'Tapa blanda',
        'fuente_bibliografica_url': 'https://x', 'isbn13': '9788411004978', 'numero_paginas': 200}
GENERICO = {'modulo': 'para_quien', 'evidencias': ['titulo', 'autores', 'categorias']}
ESPECIFICO = {'modulo': 'que_formato_elegir', 'evidencias': ['numero_paginas', 'formatos_disponibles']}


def nivel(book, blocks, cats=True):
    return tiers.tier(book, blocks, cats, lambda isbn: isbn == '9788411004978')[0]


class TiersTest(unittest.TestCase):
    def test_a_pide_dos_bloques_y_uno_especifico(self):
        self.assertEqual(nivel(BOOK, [GENERICO, ESPECIFICO]), 'A')
        self.assertEqual(nivel(BOOK, [GENERICO, GENERICO]), 'B')
        self.assertEqual(nivel(BOOK, [ESPECIFICO]), 'B')

    def test_sin_clasificacion_o_paginas_no_es_a(self):
        self.assertEqual(nivel(BOOK, [GENERICO, ESPECIFICO], cats=False), 'B')
        self.assertEqual(nivel({**BOOK, 'numero_paginas': None}, [GENERICO, ESPECIFICO]), 'B')

    def test_sinopsis_con_fuente_basta_para_b(self):
        self.assertEqual(nivel({**BOOK, 'sinopsis_completa': 's', 'sinopsis_fuente_url': 'https://y'}, []), 'B')
        self.assertEqual(nivel({**BOOK, 'sinopsis_completa': 's'}, []), 'C')

    def test_nucleo_roto_es_c_aunque_haya_texto(self):
        self.assertEqual(nivel({**BOOK, 'isbn13': '9780000000000'}, [GENERICO, ESPECIFICO]), 'C')
        self.assertEqual(nivel({**BOOK, 'autores': []}, [GENERICO, ESPECIFICO]), 'C')

    def test_portada_y_pvp_no_cuentan(self):
        self.assertEqual(nivel({**BOOK, 'pvp_centimos': 1990, 'portada_local': 'x.jpg'}, []), 'C')


if __name__ == '__main__':
    unittest.main()
