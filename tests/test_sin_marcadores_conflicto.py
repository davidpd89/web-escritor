"""Ningún fichero versionado lleva marcadores de conflicto de git (16/12/2026).

Un merge con main dejó `<<<<<<< HEAD` dentro de assets/v1-shell.js (#2314): el JS no cargaba y solo lo detectó la
regresión visual («dimensiones distintas»), 40 minutos de CI después. Este contrato lo ve en segundos.
Lee el índice (`git grep --cached`), así cubre también las páginas fuera del sparse checkout del worktree ligero.
"""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Los .md pueden citar marcadores al explicar un merge (informes de .ci/, docs).
PATRON = r'^(<<<<<<< |>>>>>>> )'


class SinMarcadoresTest(unittest.TestCase):
    def test_ningun_fichero_versionado_tiene_marcadores(self):
        r = subprocess.run(['git', 'grep', '--cached', '-I', '-n', '-E', PATRON, '--', '.', ':!*.md'],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertIn(r.returncode, (0, 1), r.stderr)
        self.assertEqual(r.stdout.strip(), '', 'marcadores de conflicto sin resolver:\n' + r.stdout[:2000])


if __name__ == '__main__':
    unittest.main()
