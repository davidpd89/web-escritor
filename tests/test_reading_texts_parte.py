"""Varios bucles de API se reparten la cola de textos con --parte K/N sin pisarse (08/12)."""
import argparse
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_texts', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class ParteTest(unittest.TestCase):
    def test_las_partes_cubren_la_cola_sin_repetir(self):
        cola = [{'id': f'isbn-{i}'} for i in range(200)]
        partes = [rt.de_mi_parte(cola, (k, 3)) for k in range(3)]
        ids = [b['id'] for p in partes for b in p]
        self.assertEqual(sorted(ids), sorted(b['id'] for b in cola))
        self.assertTrue(all(partes))

    def test_conserva_el_orden(self):
        cola = [{'id': f'isbn-{i}'} for i in range(50)]
        parte = rt.de_mi_parte(cola, (1, 2))
        self.assertEqual(parte, [b for b in cola if b in parte])

    def test_sin_parte_es_toda_la_cola(self):
        cola = [{'id': 'a'}]
        self.assertIs(rt.de_mi_parte(cola, None), cola)

    def test_argumento(self):
        self.assertEqual(rt.parte_arg('1/2'), (1, 2))
        for malo in ('2/2', 'x/2', '1'):
            with self.assertRaises(argparse.ArgumentTypeError):
                rt.parte_arg(malo)


if __name__ == '__main__':
    unittest.main()
