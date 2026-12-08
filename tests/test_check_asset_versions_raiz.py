"""check-asset-versions ve también /script.js y /styles.css, que se sirven desde la raíz (08/12).

REF_RE solo aceptaba `assets/<nombre>`: ni el check ni `--sync-refs` veían `/script.js?v=...` y quedaron páginas
escritas a mano en launch-24 y launch-33 con launch-34 declarado (al-otro-lado, tres de recomendaciones/).
"""
from __future__ import annotations

import importlib.util
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_asset_versions', ROOT / 'scripts' / 'check-asset-versions.py')
cav = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cav)


class RaizTest(unittest.TestCase):
    def test_ve_las_referencias_de_raiz(self):
        for html in ('<script defer src="/script.js?v=1"></script>', "<link href='styles.css?v=1'>",
                     '<script src="./script.js?v=1"></script>'):
            with self.subTest(html):
                self.assertEqual(len(cav.REF_RE.findall(html)), 1)

    def test_sigue_viendo_assets_y_no_inventa_raiz(self):
        self.assertEqual(cav.REF_RE.findall('<script src="/assets/v1-shell.js?v=3"></script>')[0][0], 'v1-shell.js')
        # Un asset de assets/ citado en la raíz no es el mismo fichero: no se toma por suyo.
        self.assertEqual(cav.REF_RE.findall('<script src="/v1-shell.js?v=3"></script>'), [])
        self.assertEqual(cav.REF_RE.findall('<script src="/script.json"></script>'), [])
        self.assertEqual(cav.JS_REF_RE.findall('import("/script.js?v=2")')[0][0], 'script.js')

    def test_root_assets_viven_en_la_raiz(self):
        for asset in cav.ROOT_ASSETS:
            with self.subTest(asset):
                self.assertIn(asset, cav.TRACKED_ASSETS)
                self.assertTrue((ROOT / asset).is_file())
                self.assertFalse((ROOT / 'assets' / asset).exists())

    def test_ninguna_pagina_seguida_cita_una_version_vieja_de_raiz(self):
        seguidos = subprocess.run(['git', 'ls-files', '*.html'], cwd=ROOT, capture_output=True, text=True,
                                  check=True).stdout.split()
        malos = []
        for rel in seguidos:
            ruta = ROOT / rel
            if not ruta.is_file():
                continue
            for asset, _qs, version, _q in cav.REF_RE.findall(ruta.read_text(encoding='utf-8', errors='replace')):
                if asset in cav.ROOT_ASSETS and version and version != cav.TRACKED_ASSETS[asset]:
                    malos.append(f'{rel}: {asset}?v={version}')
        self.assertEqual(malos, [], 'python scripts/check-asset-versions.py --sync-refs')


if __name__ == '__main__':
    unittest.main()
