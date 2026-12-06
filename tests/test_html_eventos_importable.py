"""Todo script que importa html_eventos debe poder cargarse por ruta (importlib), sin PYTHONPATH.

06/12/2026 (#1860): check-local-assets.py importaba html_eventos antes de añadir scripts/ a sys.path; con
`python scripts/x.py` funciona, pero los tests lo cargan con spec_from_file_location y caían con
ModuleNotFoundError. Se comprueba cargando cada script en un intérprete limpio.
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARGA = (
    "import importlib.util,sys;"
    "s=importlib.util.spec_from_file_location('m',sys.argv[1]);"
    "m=importlib.util.module_from_spec(s);s.loader.exec_module(m)"
)


class ImportablePorRuta(unittest.TestCase):
    def test_scripts_con_html_eventos_cargan_por_ruta(self):
        usuarios = [p for p in sorted((ROOT / 'scripts').glob('*.py'))
                    if p.name != 'html_eventos.py'
                    and re.search(r'^\s*(from html_eventos import|import html_eventos)', p.read_text(encoding='utf-8'), re.M)]
        self.assertTrue(usuarios)
        for p in usuarios:
            with self.subTest(script=p.name):
                r = subprocess.run([sys.executable, '-I', '-c', CARGA, str(p)], cwd=ROOT / 'tests',
                                   capture_output=True, text=True, timeout=60)
                self.assertNotIn('ModuleNotFoundError', r.stderr, r.stderr[-400:])


if __name__ == '__main__':
    unittest.main()
