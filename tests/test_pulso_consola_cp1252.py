"""El pulso no se cae por un carácter que la consola de Windows (cp1252) no sabe escribir (23/12).

Un «→» en el texto de una comprobación tumbaba el pulso antes de llegar a relanzar el despliegue perdido.
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ConsolaCp1252(unittest.TestCase):
    def test_main_reconfigura_la_salida(self):
        codigo = (ROOT / 'scripts' / 'pulso.py').read_text(encoding='utf-8')
        cuerpo = codigo.split('def main(', 1)[1]
        antes_de_argparse = cuerpo.split('argparse.ArgumentParser', 1)[0]
        self.assertIn("reconfigure(encoding='utf-8', errors='replace')", antes_de_argparse)

    def test_imprime_flecha_con_salida_cp1252(self):
        guion = (
            "import sys; sys.path.insert(0, r'%s');"
            "import importlib.util as u;"
            "s=u.spec_from_file_location('pulso', r'%s'); m=u.module_from_spec(s); s.loader.exec_module(m);"
            "import argparse\n"
            "orig=argparse.ArgumentParser.parse_args\n"
            "def corta(*a, **k): print('x \\u2192 y'); raise SystemExit(0)\n"
            "argparse.ArgumentParser.parse_args=corta\n"
            "m.main([])"
        ) % (ROOT / 'scripts', ROOT / 'scripts' / 'pulso.py')
        env = dict(os.environ, PYTHONIOENCODING='cp1252')
        r = subprocess.run([sys.executable, '-c', guion], capture_output=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))


if __name__ == '__main__':
    unittest.main()
