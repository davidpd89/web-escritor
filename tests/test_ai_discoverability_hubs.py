"""El auditor de descubribilidad IA cubre las familias del catálogo y mira las páginas, no solo robots.txt (r27)."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('ai_disc', ROOT / 'scripts/check-ai-discoverability.py')
ai = importlib.util.module_from_spec(spec)
sys.modules['ai_disc'] = ai  # @dataclass busca su módulo
spec.loader.exec_module(ai)

HUBS = ['/recomendaciones/', '/recomendaciones/autores/', '/recomendaciones/editoriales/', '/editoriales/',
        '/metodologia-editorial/']


class AuditorHubs(unittest.TestCase):
    def test_hubs_del_catalogo_en_rutas_por_defecto(self):
        for ruta in HUBS:
            self.assertIn(ruta, ai.DEFAULT_PATHS)

    def test_rutas_por_defecto_son_las_publicas(self):
        """La canónica es la URL pública (sin .html, rutas_publicas): /autor.html daba «canonical mismatch» (06/12)."""
        sys.path.insert(0, str(ROOT / 'scripts'))
        import rutas_publicas
        for ruta in ai.DEFAULT_PATHS:
            fichero = rutas_publicas.fichero_de_ruta(ROOT, ruta).relative_to(ROOT).as_posix()
            self.assertEqual(rutas_publicas.ruta_de_fichero(fichero), ruta)

    def test_los_workflows_comprueban_las_paginas(self):
        for wf in ('content-index-check.yml', 'global-discoverability-closure-qa.yml'):
            texto = (ROOT / '.github/workflows' / wf).read_text(encoding='utf-8')
            self.assertIn('check-ai-discoverability.py --site-root . --strict-pages', texto, wf)

    def test_un_hub_ausente_falla_en_modo_estricto(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fallos = ai.check_pages(Path(d), ['/recomendaciones/'], True)
        self.assertTrue(any(f.level == 'FAIL' for f in fallos))


if __name__ == '__main__':
    unittest.main()
