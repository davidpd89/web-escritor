"""metodologia-editorial/index.html es la única página de build-editoriales.py que se guarda en git.

29/12/2026: #3393 cambió la política de seguridad que escribe el generador y no la página guardada; en main fallaban la
paridad de editoriales y el buscador. Aquí se ve en la propia PR, en un segundo y sin nada generado."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_editoriales', ROOT / 'scripts/build-editoriales.py')
editoriales = importlib.util.module_from_spec(spec)
spec.loader.exec_module(editoriales)


class MetodologiaAlDiaTest(unittest.TestCase):
    def test_la_pagina_guardada_es_la_que_escribe_el_generador(self):
        ruta = Path(editoriales.METHODOLOGY_SLUG) / 'index.html'
        with tempfile.TemporaryDirectory() as tmp:
            editoriales.build(ROOT / 'data/editoriales.json', Path(tmp), editoriales.site_today(), False)
            self.assertEqual((Path(tmp) / ruta).read_text(encoding='utf-8'), (ROOT / ruta).read_text(encoding='utf-8'),
                             'python scripts/build-editoriales.py --data data/editoriales.json --output .')


if __name__ == '__main__':
    unittest.main()
