"""El árbol de publicación perdido se recrea; nunca se limpia el repositorio que lo contiene (textos parados 20-29/11)."""
import importlib.util
import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('publish_reading_refresh', ROOT / 'scripts/publish-reading-refresh.py')
pub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pub)


class CleanMainTree(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        # Los GIT_* de un hook apuntarían estas órdenes a otro repositorio.
        env = unittest.mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        links = unittest.mock.patch.object(pub, 'link_node_modules')
        links.start()
        self.addCleanup(links.stop)
        base = Path(tmp.name).resolve()
        self.origin, self.repo = base / 'origin', base / 'repo'
        self.git('init', '-q', '-b', 'main', str(self.origin), cwd=base)
        (self.origin / 'dato.txt').write_text('main', encoding='utf-8')
        (self.origin / '.gitignore').write_text('.local/\nnode_modules\n', encoding='utf-8')
        self.git('add', '.', cwd=self.origin)
        self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x', cwd=self.origin)
        self.git('clone', '-q', str(self.origin), str(self.repo), cwd=base)
        (self.repo / 'dato.txt').write_text('trabajo', encoding='utf-8')
        (self.repo / 'nuevo.txt').write_text('trabajo', encoding='utf-8')
        self.tree = self.repo / '.local/reading-texts/main'

    def git(self, *args, cwd):
        subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True)

    def check(self):
        self.assertEqual(pub.clean_main_tree(self.repo, self.tree), self.tree)
        self.assertEqual((self.tree / 'dato.txt').read_text(encoding='utf-8'), 'main')
        self.assertEqual((self.repo / 'dato.txt').read_text(encoding='utf-8'), 'trabajo')
        self.assertTrue((self.repo / 'nuevo.txt').exists())

    def test_tree_without_git_is_rebuilt_and_the_parent_is_untouched(self):
        self.tree.mkdir(parents=True)
        target = self.repo / 'node_modules'
        target.mkdir()
        (target / 'paquete').write_text('x', encoding='utf-8')
        if os.name == 'nt':
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.tree / 'node_modules'), str(target)], check=True,
                           stdout=subprocess.DEVNULL)
        else:
            (self.tree / 'node_modules').symlink_to(target, target_is_directory=True)
        self.check()
        self.assertTrue((target / 'paquete').exists())

    def test_leftovers_are_set_aside_not_deleted(self):
        self.tree.mkdir(parents=True)
        (self.tree / 'resto.txt').write_text('x', encoding='utf-8')
        self.check()
        self.assertEqual(len(list(self.tree.parent.glob('main.perdido-*/resto.txt'))), 1)

    def test_lost_git_file_of_a_registered_worktree(self):
        self.check()
        (self.tree / '.git').unlink()
        self.check()

    def test_git_file_pointing_to_a_pruned_record(self):
        self.tree.mkdir(parents=True)
        (self.tree / '.git').write_text('gitdir: ' + str(self.repo / '.git/worktrees/podado'), encoding='utf-8')
        self.check()

    def test_healthy_tree_is_reused_and_cleaned(self):
        self.check()
        (self.tree / 'dato.txt').write_text('sucio', encoding='utf-8')
        self.check()
        self.assertEqual(list(self.tree.parent.glob('main.perdido-*')), [])


if __name__ == '__main__':
    unittest.main()
