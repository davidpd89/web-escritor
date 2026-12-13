"""Incluye las regresiones del conductor Instant en la suite Python existente."""
from pathlib import Path
import shutil
import subprocess
import unittest


class RespuestaInstantTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Se necesita Node para el conductor web')
    def test_short_finished_response_and_partial_json(self):
        root = Path(__file__).resolve().parents[1]
        subprocess.run(['node', 'tests/test_gpt_respuesta.mjs'], cwd=root, check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
