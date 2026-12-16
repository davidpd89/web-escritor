"""Dos PR que cambian el mismo asset ya no chocan en `?v=` (ADR 0006 fase 2, 16/12/2026).

Antes, cada edición de un asset exigía subir su `?v=N` en TRACKED_ASSETS, en las páginas, en los builders y en el candado
de hashes, y regenerar-pr.yml lo subía solo: dos PR que tocaban reading-catalogue.js pasaban las dos a N+1 en las
mismas líneas y, al fusionar una, la otra quedaba DIRTY (#2334 → #2336 y #2347).
"""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rp = cargar('regenerar_pr', 'regenerar_pr.py')
CHECK = ROOT / 'scripts' / 'check-asset-versions.py'


def git(cwd, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd,
                          capture_output=True, text=True, encoding='utf-8')


class SinChoqueTest(unittest.TestCase):
    def repo(self, tmp):
        raiz = Path(tmp)
        (raiz / 'assets').mkdir()
        (raiz / 'scripts').mkdir()
        (raiz / 'assets/reading-catalogue.js').write_text('\n'.join(f'linea {i}' for i in range(30)) + '\n', encoding='utf-8')
        (raiz / 'index.html').write_text('<script src="assets/reading-catalogue.js?v=95"></script>\n', encoding='utf-8')
        (raiz / 'scripts/check-asset-versions.py').write_text(
            'TRACKED_ASSETS = {\n    "reading-catalogue.js": "95",\n}\n', encoding='utf-8')
        (raiz / 'scripts/asset-version-hashes.json').write_text(
            '{"reading-catalogue.js": {"sha256": "viejo", "version": "95"}}\n', encoding='utf-8')
        git(raiz, 'init', '-q', '-b', 'main')
        git(raiz, 'add', '.')
        git(raiz, 'commit', '-qm', 'base')
        return raiz

    def editar(self, raiz, rama, linea, texto):
        git(raiz, 'checkout', '-q', '-b', rama, 'main')
        ruta = raiz / 'assets/reading-catalogue.js'
        lineas = ruta.read_text(encoding='utf-8').split('\n')
        lineas[linea] = texto
        ruta.write_text('\n'.join(lineas), encoding='utf-8')
        # El flujo de CI de la PR (regenerar-pr.yml) corre esto sobre la rama: antes subía ?v=95 → 96.
        self.assertEqual(rp.main(['--raiz', str(raiz)]), 0)
        git(raiz, 'commit', '-qam', rama)
        git(raiz, 'checkout', '-q', 'main')

    def test_dos_ramas_que_editan_el_mismo_asset_se_fusionan_sin_conflicto(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.repo(tmp)
            self.editar(raiz, 'pr-a', 2, 'cambio A')
            self.editar(raiz, 'pr-b', 25, 'cambio B')
            self.assertEqual(git(raiz, 'merge', '-q', 'pr-a').returncode, 0)
            fusion = git(raiz, 'merge', '-q', '--no-edit', 'pr-b')
            self.assertEqual(fusion.returncode, 0, fusion.stdout + fusion.stderr)
            self.assertIn('?v=95', (raiz / 'index.html').read_text(encoding='utf-8'))
            self.assertIn('"reading-catalogue.js": "95"', (raiz / 'scripts/check-asset-versions.py').read_text(encoding='utf-8'))

    def test_editar_un_asset_no_toca_referencias_ni_candado(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = self.repo(tmp)
            self.editar(raiz, 'pr-a', 2, 'cambio A')
            cambiados = git(raiz, 'diff', '--name-only', 'main', 'pr-a').stdout.split()
            self.assertEqual(cambiados, ['assets/reading-catalogue.js'])


class ChequeoTest(unittest.TestCase):
    def test_contenido_distinto_del_registrado_ya_no_exige_subir_version(self):
        mod = cargar('check_asset_versions', 'check-asset-versions.py')
        self.assertFalse(hasattr(mod, 'check_hashes'))
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / 'assets').mkdir()
            asset = next(iter(mod.TRACKED_ASSETS))
            (raiz / 'assets' / asset).write_text('contenido nuevo', encoding='utf-8')
            html = raiz / 'p.html'
            html.write_text(f'<script src="assets/{asset}?v={mod.TRACKED_ASSETS[asset]}"></script>', encoding='utf-8')
            mod.ROOT = raiz
            mod.git_tracked_html = lambda: [html]
            mod.git_tracked_js = lambda: []
            mod.HASH_LOCK_PATH = raiz / 'hashes.json'
            mod.HASH_LOCK_PATH.write_text(f'{{"{asset}": {{"version": "{mod.TRACKED_ASSETS[asset]}", "sha256": "viejo"}}}}', encoding='utf-8')
            self.assertEqual(mod.main(), 0)


if __name__ == '__main__':
    unittest.main()
