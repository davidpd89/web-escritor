"""bump-asset-version funciona en un worktree ligero (10/12/2026).

Allí las páginas A_MANO de recomendaciones/ están versionadas pero fuera del sparse checkout: el bump se las
saltaba y «Comprobaciones del artefacto» caía por ?v= viejo (#2047, #2071, #2079). Ahora se reescriben en el índice.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bump_asset_version', ROOT / 'scripts' / 'bump-asset-version.py')
bump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bump)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True, check=True).stdout


class LigeroTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, 'init', '-q')
        git(self.repo, 'config', 'user.email', 't@t')
        git(self.repo, 'config', 'user.name', 't')
        (self.repo / 'fuera.html').write_text('<script src="/assets/x.js?v=1"></script>\n', encoding='utf-8')
        (self.repo / 'dentro.html').write_text('<script src="/assets/x.js?v=1"></script>\n', encoding='utf-8')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-qm', 'base')
        # Como en el sparse checkout: versionado, marcado skip-worktree y ausente del disco.
        git(self.repo, 'update-index', '--skip-worktree', 'fuera.html')
        (self.repo / 'fuera.html').unlink()
        self._root = bump.ROOT
        bump.ROOT = self.repo

    def tearDown(self):
        bump.ROOT = self._root
        self.tmp.cleanup()

    def test_sin_testigo_es_ligero(self):
        self.assertFalse(bump.generados_presentes(self.repo))

    def test_lista_lo_versionado_aunque_no_este_en_disco(self):
        rels = {p.relative_to(self.repo).as_posix() for p in bump.tracked_files(ligero=True)}
        self.assertEqual(rels, {'fuera.html', 'dentro.html'})

    def test_reescribe_en_el_indice_lo_que_no_esta_en_disco(self):
        hits = bump.patch_index_only('fuera.html', re.compile(rb'x\.js\?v=1'), b'x.js?v=2')
        self.assertEqual(hits, 1)
        self.assertIn('x.js?v=2', git(self.repo, 'show', ':fuera.html'))
        self.assertFalse((self.repo / 'fuera.html').exists())
        self.assertEqual(git(self.repo, 'diff', '--cached', '--name-only').split(), ['fuera.html'])

    def test_conserva_skip_worktree_y_un_add_a_no_lo_borra(self):
        # #2314 (15/12/2026): --cacheinfo quitaba el bit skip-worktree; el fichero ausente pasaba a verse borrado
        # y el `git add -A` del trabajador commiteó el borrado de tres páginas a mano.
        bump.patch_index_only('fuera.html', re.compile(rb'x\.js\?v=1'), b'x.js?v=2')
        # Sin el bit, el fichero ausente saldría «MD» (modificado en índice y borrado en disco).
        self.assertEqual(git(self.repo, 'status', '--porcelain', '--', 'fuera.html').strip(), 'M  fuera.html')
        git(self.repo, 'add', '-A')
        self.assertIn('x.js?v=2', git(self.repo, 'show', ':fuera.html'))

    def test_localiza_de_una_vez_los_que_citan_el_recurso(self):
        (self.repo / 'otro.html').write_text('<p>sin recurso</p>\n', encoding='utf-8')
        git(self.repo, 'add', 'otro.html')
        self.assertEqual(bump.citan_en_indice(b'x.js?v=1'), {'fuera.html', 'dentro.html'})
        self.assertEqual(bump.citan_en_indice(b'x.js?v=9'), set())

    def test_sin_coincidencias_no_toca_el_indice(self):
        self.assertEqual(bump.patch_index_only('fuera.html', re.compile(rb'y\.js\?v=1'), b'y.js?v=2'), 0)
        self.assertEqual(git(self.repo, 'diff', '--cached', '--name-only'), '')


if __name__ == '__main__':
    unittest.main()
