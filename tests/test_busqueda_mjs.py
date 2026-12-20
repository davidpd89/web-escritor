"""Los tests de node del buscador del catálogo (tests/test-busqueda-*.mjs) corren con pytest.

20/12: ningún workflow lanzaba esos .mjs, así que un cambio en el motor o en su oráculo podía romperlos sin que la
CI se enterase. Este envoltorio los ejecuta con `node --test`; sin node en la máquina se salta.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'tests').glob('test-busqueda-*.mjs'))


@unittest.skipUnless(shutil.which('node'), 'node no está instalado')
class BusquedaNode(unittest.TestCase):
    def test_hay_tests_del_buscador(self):
        self.assertTrue(TESTS, 'no se encontró ningún tests/test-busqueda-*.mjs')

    def test_los_tests_del_buscador_pasan(self):
        r = subprocess.run(['node', '--test', *TESTS], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-4000:] + r.stderr[-2000:])


if __name__ == '__main__':
    unittest.main()
