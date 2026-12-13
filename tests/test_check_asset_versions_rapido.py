"""check-asset-versions --solo-versionado no materializa el árbol generado (13/12).

Sin la opción, `arbol_publicado.listar` materializa unas 6800 páginas en un worktree nuevo (más de 4 minutos) solo
para listarlas. La opción lista el código fuente versionado y debe terminar en segundos.
"""
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'check-asset-versions.py'


class SoloVersionadoTest(unittest.TestCase):
    def test_no_llama_a_listar_que_materializa(self):
        texto = SCRIPT.read_text(encoding='utf-8')
        self.assertIn('arbol_publicado.versionados(ROOT', texto)
        self.assertEqual(texto.count('arbol_publicado.listar('), 1, 'solo _listar puede llamar a listar')

    def test_termina_en_segundos_y_pasa(self):
        t0 = time.monotonic()
        r = subprocess.run([sys.executable, str(SCRIPT), '--solo-versionado'], cwd=ROOT,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-800:])
        self.assertLess(time.monotonic() - t0, 60)


if __name__ == '__main__':
    unittest.main()
