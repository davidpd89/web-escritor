"""Los bucles locales publican con el código de main y no con el de cuando arrancó la tarea (26/12/2026)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from ci import proceso  # noqa: E402


class ArbolEnMain(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.origen, self.principal, self.bucle = base / 'origen', base / 'principal', base / 'bucle'
        self.origen.mkdir()
        self.g(self.origen, 'init', '-q', '-b', 'main')
        self.escribe('viejo')
        self.g(base, 'clone', '-q', str(self.origen), str(self.principal))
        self.g(self.principal, 'worktree', 'add', '-q', '--detach', str(self.bucle), 'origin/main')
        self.escribe('nuevo')

    def g(self, donde, *args):
        proceso.git(['git', '-c', 'user.name=x', '-c', 'user.email=x@example.com', '-c', 'commit.gpgsign=false', *args],
                    cwd=donde, check=True, capture_output=True)

    def escribe(self, texto):
        (self.origen / 'regla.txt').write_text(texto, encoding='utf-8')
        self.g(self.origen, 'add', 'regla.txt')
        self.g(self.origen, 'commit', '-q', '-m', texto)

    def regla(self, arbol):
        return (arbol / 'regla.txt').read_text(encoding='utf-8')

    def test_el_arbol_del_bucle_se_pone_en_main(self):
        self.assertTrue(proceso.arbol_en_main(self.bucle))
        self.assertEqual(self.regla(self.bucle), 'nuevo')

    def test_no_toca_trabajo_a_medias_ni_una_rama_ni_el_checkout_principal(self):
        (self.bucle / 'regla.txt').write_text('a medias', encoding='utf-8')
        self.assertFalse(proceso.arbol_en_main(self.bucle))
        self.assertEqual(self.regla(self.bucle), 'a medias')
        self.g(self.bucle, 'checkout', '-q', '-f', '-b', 'trabajo')
        self.assertFalse(proceso.arbol_en_main(self.bucle))
        self.g(self.principal, 'checkout', '-q', '--detach')
        self.assertFalse(proceso.arbol_en_main(self.principal))
        self.assertEqual([self.regla(self.bucle), self.regla(self.principal)], ['viejo', 'viejo'])

    def test_un_fallo_de_git_no_impide_publicar(self):
        with mock.patch.object(proceso, 'git', side_effect=subprocess.CalledProcessError(128, 'git')):
            self.assertFalse(proceso.arbol_en_main(self.bucle))


if __name__ == '__main__':
    unittest.main()
