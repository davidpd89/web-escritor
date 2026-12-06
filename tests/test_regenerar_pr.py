import importlib.util
import os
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
            resolve_asset_path=Path,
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
            (raiz / 'tests').mkdir()
            fixture = "CSS = 'reading-catalogue.css?v=36'\n"
            (raiz / 'tests/test_x.py').write_text(fixture, encoding='utf-8')
            subprocess.run(['git', 'init', '-q'], cwd=raiz, check=True)
            subprocess.run(['git', 'add', '.'], cwd=raiz, check=True)

            self.assertEqual(rp.subir_version('reading-catalogue.css', '36', root=raiz, chequeo=chequeo), '37')

            self.assertIn('"reading-catalogue.css": "37"', chequeo.read_text(encoding='utf-8'))
            self.assertIn('"otro.css": "36"', chequeo.read_text(encoding='utf-8'))
            self.assertIn('reading-catalogue.css?v=37', (raiz / 'scripts/build-x.py').read_text(encoding='utf-8'))
            self.assertEqual((raiz / 'recomendaciones/año.html').read_text(encoding='utf-8'),
                             '<link href="../assets/reading-catalogue.css?v=37"><link href="../assets/otro.css?v=36">')
            # Los fixtures de tests/ citan versiones fijas a propósito (#1789 reescribía este mismo test).
            self.assertEqual((raiz / 'tests/test_x.py').read_text(encoding='utf-8'), fixture)

    def test_version_sin_numero_final_para_con_motivo(self):
        with self.assertRaisesRegex(SystemExit, 'sin número final'):
            rp.subir_version('a.css', '2024-rc', root=Path('.'), chequeo=Path('no-existe'))

    def test_siguiente_version_sube_el_numero_final(self):
        """06/12 (#1859): `script.js?v=202610-launch-33` no convergía en 20 rondas."""
        self.assertEqual(rp.siguiente_version('36'), '37')
        self.assertEqual(rp.siguiente_version('202610-launch-33'), '202610-launch-34')
        self.assertEqual(rp.siguiente_version('r09'), 'r10')
        self.assertIsNone(rp.siguiente_version('2024-rc'))


class RegenerarTest(unittest.TestCase):
    def test_sube_los_importadores_en_rondas_sucesivas(self):
        # core cambió; subirlo reescribe su ?v= dentro de widget, que pasa a estar cambiado en la ronda 2.
        rondas = [[('core.mjs', '4')], [('widget.js', '7')], []]
        subidos = []
        hecho = rp.regenerar(root=Path('.'), detectar=lambda _c: rondas.pop(0),
                             subir=lambda a, v, **_: subidos.append((a, v)))
        self.assertEqual(hecho, ['core.mjs', 'widget.js'])
        self.assertEqual(subidos, [('core.mjs', '4'), ('widget.js', '7')])

    def test_sin_convergencia_falla_en_vez_de_girar(self):
        with self.assertRaises(SystemExit):
            rp.regenerar(root=Path('.'), detectar=lambda _c: [('a.css', '1')], subir=lambda *a, **k: None)

    def test_sin_cambios_no_sube_nada(self):
        self.assertEqual(rp.regenerar(root=Path('.'), detectar=lambda _c: [], subir=None), [])


class VersionesTest(unittest.TestCase):
    def test_recarga_el_fuente_aunque_tamano_y_fecha_coincidan(self):
        with tempfile.TemporaryDirectory() as tmp:
            chequeo = Path(tmp) / 'check-asset-versions.py'
            chequeo.write_text('TRACKED_ASSETS = {"x.css": "1"}\n', encoding='utf-8')
            self.assertEqual(rp.versiones(chequeo).TRACKED_ASSETS, {'x.css': '1'})
            fecha = chequeo.stat().st_mtime_ns
            chequeo.write_text('TRACKED_ASSETS = {"x.css": "2"}\n', encoding='utf-8')
            os.utime(chequeo, ns=(fecha, fecha))
            self.assertEqual(rp.versiones(chequeo).TRACKED_ASSETS, {'x.css': '2'})

    def test_carga_el_chequeo_real_del_repo(self):
        mod = rp.versiones()
        self.assertTrue(mod.TRACKED_ASSETS)
        self.assertTrue(callable(mod.update_hashes))


if __name__ == '__main__':
    unittest.main()
