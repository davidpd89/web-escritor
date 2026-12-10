"""La cobertura de Pagefind compara rutas canónicas: /premios = /premios.html (10/12/2026).

Registro y índice no tienen por qué usar la misma forma de la URL; comparar cadenas crudas dejó en rojo
la auditoría nocturna con autor/awards, author, press, events y fairs.
"""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PagefindRutaCanonicaTest(unittest.TestCase):
    def test_node(self):
        r = subprocess.run(['node', '--test', 'qa/ruta-canonica.test.mjs'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', check=False)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

    def test_la_cobertura_no_compara_rutas_crudas(self):
        texto = (ROOT / 'qa/production-pagefind-coverage.mjs').read_text(encoding='utf-8')
        self.assertIn('rutaCanonica(', texto)
        self.assertIn('canon(u)===expected', texto)
        self.assertNotIn('.pathname===expected', texto)


if __name__ == '__main__':
    unittest.main()
