"""Solo se cancelan runs de commits superados de PR abiertas; main y ramas sin PR nunca (03/12)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cancelar_obsoletos', ROOT / 'scripts/cancelar_obsoletos.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def run(i, rama, sha):
    return {'databaseId': i, 'headBranch': rama, 'headSha': sha, 'workflowName': 'w'}


class SuperadosTest(unittest.TestCase):
    def test_solo_commits_viejos_de_pr_abiertas(self):
        cabezas = {'feat/a': 'nuevo', 'main': 'x'}
        runs = [run(1, 'feat/a', 'viejo'), run(2, 'feat/a', 'nuevo'), run(3, 'main', 'otro'),
                run(4, 'sin-pr', 'zzz'), run(1, 'feat/a', 'viejo')]  # el mismo run en dos estados
        self.assertEqual([r['databaseId'] for r in mod.superados(cabezas, runs)], [1])

    def test_siempre_force_cancel(self):
        # gh run cancel dejaba el run «queued» o «in_progress» (03/12); force-cancel lo cierra
        for estado in ('queued', 'pending', 'in_progress'):
            self.assertIn('force-cancel', mod.orden_cancelar({'databaseId': 1, 'status': estado})[-1])


if __name__ == '__main__':
    unittest.main()
