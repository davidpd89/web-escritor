"""06/12/2026 (run 47606874095): en el checkout parcial (filter: blob:none) `cat-file --batch` pedía cada blob de la
base por separado y el selector de check-links agotó los 40 min con una PR de datos. Los blobs llegan en un lote."""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('link_selection_prefetch', ROOT / 'scripts/select-link-check-inputs.py')
selector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selector)


def git(cwd, *args, env=None):
    return subprocess.check_output(['git', *args], cwd=cwd, stderr=subprocess.PIPE, env=env).decode('utf-8')


class PrefetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.origin = base / 'origin'
        self.origin.mkdir()
        git(self.origin, 'init', '-q')
        git(self.origin, 'config', 'uploadpack.allowFilter', 'true')
        git(self.origin, 'config', 'uploadpack.allowAnySHA1InWant', 'true')
        self.pages = [f'p{i}/index.html' for i in range(5)]
        for page in self.pages:
            (self.origin / page).parent.mkdir()
            (self.origin / page).write_text(f'<a href="/{page}">x</a>', encoding='utf-8')
        git(self.origin, 'add', '-A')
        git(self.origin, '-c', 'user.name=QA', '-c', 'user.email=qa@example.invalid', 'commit', '-qm', 'base')
        self.rev = git(self.origin, 'rev-parse', 'HEAD').strip()
        self.clone = base / 'clone'
        git(base, 'clone', '-q', '--no-checkout', '--filter=blob:none', self.origin.as_uri(), str(self.clone))

    def tearDown(self):
        self.tmp.cleanup()

    def present(self, page):
        env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
        return subprocess.run(['git', 'cat-file', '-e', f'{self.rev}:{page}'], cwd=self.clone, env=env,
                              stderr=subprocess.DEVNULL).returncode == 0

    def test_partial_clone_trae_los_blobs_de_una_vez(self):
        self.assertFalse(any(self.present(p) for p in self.pages))
        self.assertEqual(selector._prefetch(self.clone, self.rev, self.pages[:3]), 3)
        self.assertEqual([self.present(p) for p in self.pages], [True, True, True, False, False])
        blobs = selector._blobs(self.clone, self.rev, self.pages[:3] + ['no-existe.html'])
        self.assertEqual(sorted(blobs), self.pages[:3])

    def test_clon_completo_no_pide_nada(self):
        self.assertEqual(selector._prefetch(self.origin, self.rev, self.pages), 0)


if __name__ == '__main__':
    unittest.main()
