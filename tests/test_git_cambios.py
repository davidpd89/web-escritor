"""git_cambios.nombres: rutas con tilde sin citar y renombrados como dos rutas (CI-006 de la auditoría, 06/12)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import git_cambios  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]


def git(cwd, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd, check=True,
                          capture_output=True).stdout.decode().strip()


class NombresTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, 'init', '-q')
        (self.repo / 'viejo.html').write_text('<p>uno dos tres cuatro cinco seis siete</p>\n' * 5, encoding='utf-8')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'base')
        self.base = git(self.repo, 'rev-parse', 'HEAD')
        git(self.repo, 'mv', 'viejo.html', 'nuevo.html')
        (self.repo / 'españa con espacio.html').write_text('x', encoding='utf-8')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-qm', 'cambio')

    def tearDown(self):
        self.tmp.cleanup()

    def test_tildes_espacios_y_renombrados(self):
        rutas = git_cambios.nombres(self.base, 'HEAD', cwd=self.repo)
        self.assertEqual(sorted(rutas), ['españa con espacio.html', 'nuevo.html', 'viejo.html'])

    def test_git_a_secas_las_citaba_y_perdia_la_vieja(self):
        """La causa: sin -z ni --no-renames, la ruta con ñ sale en octal y la renombrada solo con su nombre nuevo."""
        crudo = git(self.repo, '-c', 'core.quotepath=true', '-c', 'diff.renames=true', 'diff', '--name-only',
                    self.base, 'HEAD').splitlines()
        self.assertNotIn('españa con espacio.html', crudo)
        self.assertNotIn('viejo.html', crudo)

    def test_rango_imposible_lanza(self):
        with self.assertRaises(subprocess.CalledProcessError):
            git_cambios.nombres('no-existe', 'HEAD', cwd=self.repo)

    def test_los_selectores_usan_el_modulo(self):
        """Ningún selector de CI vuelve a leer `git diff --name-only` por líneas."""
        for rel in ('scripts/ci_plan.py', 'scripts/ci-select-reflow.py', 'scripts/ci_content_lane.py'):
            texto = (RAIZ / rel).read_text(encoding='utf-8')
            self.assertIn('git_cambios.nombres(', texto, rel)
            self.assertNotIn("'diff', '--name-only'", texto, rel)
            self.assertNotIn('"diff", "--name-only"', texto, rel)
        self.assertIn("'--no-renames', '-z'", (RAIZ / 'scripts/ci_relevante.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
