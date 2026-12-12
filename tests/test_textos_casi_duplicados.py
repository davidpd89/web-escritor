"""Detector de textos casi duplicados: pilla copias y parafraseos ligeros, calla ante textos distintos. Sin red."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import textos_casi_duplicados as t  # noqa: E402

BASE = 'Una joven aprendiz de cartografa descubre un mapa antiguo que senala una isla que nadie ha visitado jamas'


class ShinglesTests(unittest.TestCase):
    def test_ignora_signos_y_mayusculas(self):
        self.assertEqual(t.shingles('¡Hola, Mundo! Es un test.', 3), t.shingles('hola mundo es un TEST', 3))

    def test_vacio_y_corto(self):
        self.assertEqual(t.shingles('', 5), set())
        self.assertEqual(len(t.shingles('dos palabras', 5)), 1)


class ParejasTests(unittest.TestCase):
    def test_copia_exacta_es_pareja_con_jaccard_1(self):
        pares, n = t.parejas_parecidas([('a', BASE), ('b', BASE)])
        self.assertEqual(n, 2)
        self.assertEqual(pares, [('a', 'b', 1.0)])

    def test_cambio_pequeno_sigue_siendo_pareja(self):
        otro = BASE + ' en el mar'
        pares, _ = t.parejas_parecidas([('a', BASE), ('b', otro)], umbral=0.5)
        self.assertEqual([(p[0], p[1]) for p in pares], [('a', 'b')])

    def test_textos_distintos_no_son_pareja(self):
        pares, _ = t.parejas_parecidas([('a', BASE), ('b', 'Manual de jardineria urbana para balcones pequenos con poca luz solar directa')])
        self.assertEqual(pares, [])

    def test_ignora_vacios(self):
        pares, n = t.parejas_parecidas([('a', ''), ('b', None), ('c', BASE)])
        self.assertEqual((pares, n), ([], 1))

    def test_umbral_alto_descarta(self):
        pares, _ = t.parejas_parecidas([('a', BASE), ('b', BASE + ' en el mar')], umbral=0.99)
        self.assertEqual(pares, [])


if __name__ == '__main__':
    unittest.main()
