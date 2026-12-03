import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SPEC = importlib.util.spec_from_file_location(
    'regenerar_pr', Path(__file__).resolve().parents[1] / 'scripts' / 'regenerar_pr.py')
rp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rp)


class SustituirTest(unittest.TestCase):
    def test_solo_el_asset_y_la_version_exactos(self):
        texto = ('<link href="/assets/reading-catalogue.css?v=36">'
                 '<link href="/assets/x-reading-catalogue.css?v=36">'
                 '<link href="/assets/reading-catalogue.css?v=360">')
        self.assertEqual(rp.sustituir(texto, 'reading-catalogue.css', '36', '37'),
                         '<link href="/assets/reading-catalogue.css?v=37">'
                         '<link href="/assets/x-reading-catalogue.css?v=36">'
                         '<link href="/assets/reading-catalogue.css?v=360">')


class AssetsCambiadosTest(unittest.TestCase):
    def test_mismo_criterio_que_check_hashes(self):
        mod = SimpleNamespace(
            TRACKED_ASSETS={'a.css': '3', 'b.css': '5', 'c.css': '2', 'd.css': '1'},
            load_hash_lock=lambda: {'a.css': {'version': '3', 'sha256': 'viejo'},
                                    'b.css': {'version': '5', 'sha256': 'igual'},
                                    'c.css': {'version': '1', 'sha256': 'otro'}},
            resolve_asset_path=lambda a: Path(a),
            sha256_of=lambda p: 'igual' if p.name == 'b.css' else 'nuevo')
        # b sin cambios; c ya subió versión sin registrar (lo arregla --update-hashes); d sin entrada.
        self.assertEqual(rp.assets_cambiados(mod), [('a.css', '3')])


class SubirVersionTest(unittest.TestCase):
    def test_sube_en_paginas_builders_y_tracked_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / 'scripts').mkdir()
            (raiz / 'recomendaciones').mkdir()
            chequeo = raiz / 'scripts/check-asset-versions.py'
            chequeo.write_text('TRACKED_ASSETS = {\n    "reading-catalogue.css": "36",\n    "otro.css": "36",\n}\n',
                               encoding='utf-8')
            (raiz / 'scripts/build-x.py').write_text("CSS = '/assets/reading-catalogue.css?v=36'\n", encoding='utf-8')
            (raiz / 'recomendaciones/año.html').write_text(
                '<link href="../assets/reading-catalogue.css?v=36"><link href="../assets/otro.css?v=36">',
                encoding='utf-8')
            subprocess.run(['git', 'init', '-q'], cwd=raiz, check=True)
            subprocess.run(['git', 'add', '.'], cwd=raiz, check=True)

            self.assertEqual(rp.subir_version('reading-catalogue.css', '36', root=raiz, chequeo=chequeo), '37')

            self.assertIn('"reading-catalogue.css": "37"', chequeo.read_text(encoding='utf-8'))
            self.assertIn('"otro.css": "36"', chequeo.read_text(encoding='utf-8'))
            self.assertIn('reading-catalogue.css?v=37', (raiz / 'scripts/build-x.py').read_text(encoding='utf-8'))
            self.assertEqual((raiz / 'recomendaciones/año.html').read_text(encoding='utf-8'),
                             '<link href="../assets/reading-catalogue.css?v=37"><link href="../assets/otro.css?v=36">')

    def test_version_no_numerica_no_toca_nada(self):
        self.assertIsNone(rp.subir_version('a.css', '2024-rc', root=Path('.'), chequeo=Path('no-existe')))


if __name__ == '__main__':
    unittest.main()
