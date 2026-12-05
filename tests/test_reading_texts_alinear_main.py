"""La publicación de textos corre con el código de origin/main, no con el del arranque del bucle (05/12/2026).

El bucle vive 23,5 h en un checkout desacoplado; el publicador de la víspera rechazaba como «fuera de lo permitido»
los sitemap-*.xml que el builder de main ya generaba y la publicación caía dos noches sin PR.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reading_branch_retry import load  # noqa: E402

texts = load('texts_alinear_main', 'scripts/reading-texts.py')


def git(cwd, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd, check=True,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()


class AlinearConMain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.origin, self.clone = base / 'origin', base / 'clone'
        self.origin.mkdir()
        git(self.origin, 'init', '-q', '-b', 'main')
        (self.origin / 'a.txt').write_text('1')
        git(self.origin, 'add', '.')
        git(self.origin, 'commit', '-q', '-m', 'uno')
        git(base, 'clone', '-q', str(self.origin), str(self.clone))
        git(self.clone, 'checkout', '-q', '--detach', 'origin/main')
        (self.origin / 'a.txt').write_text('2')
        git(self.origin, 'commit', '-q', '-am', 'dos')
        self.llamadas = []

    def tearDown(self):
        self.tmp.cleanup()

    def ejecutar(self, cmd, **kw):
        if cmd[0] == 'git':
            return subprocess.run(cmd, **kw)
        self.llamadas.append((cmd, kw['env']))
        return subprocess.CompletedProcess(cmd, 7)

    def alinear(self, entorno=None):
        return texts.alinear_con_main(self.clone, self.ejecutar, {} if entorno is None else entorno, ['publish'])

    def test_checkout_atrasado_se_adelanta_y_relanza_con_el_codigo_nuevo(self):
        self.assertEqual(self.alinear(), 7)
        self.assertEqual(git(self.clone, 'rev-parse', 'HEAD'), git(self.origin, 'rev-parse', 'HEAD'))
        cmd, env = self.llamadas[0]
        self.assertEqual(cmd[-1], 'publish')
        self.assertEqual(env[texts.REALINEADO], '1')

    def test_relanzado_no_vuelve_a_relanzar(self):
        self.assertIsNone(self.alinear({texts.REALINEADO: '1'}))
        self.assertEqual(self.llamadas, [])

    def test_ya_alineado_sigue_sin_relanzar(self):
        git(self.clone, 'checkout', '-q', '--detach', 'origin/main')
        git(self.clone, 'fetch', '-q', 'origin', 'main')
        git(self.clone, 'checkout', '-q', '--detach', 'FETCH_HEAD')
        self.assertIsNone(self.alinear())
        self.assertEqual(self.llamadas, [])

    def test_rama_o_cambios_propios_no_se_pisan(self):
        (self.clone / 'a.txt').write_text('mio')
        self.assertIsNone(self.alinear())
        self.assertEqual((self.clone / 'a.txt').read_text(), 'mio')
        git(self.clone, 'checkout', '-q', '.')
        git(self.clone, 'checkout', '-q', '-b', 'trabajo')
        before = git(self.clone, 'rev-parse', 'HEAD')
        self.assertIsNone(self.alinear())
        self.assertEqual(git(self.clone, 'rev-parse', 'HEAD'), before)


if __name__ == '__main__':
    unittest.main()
