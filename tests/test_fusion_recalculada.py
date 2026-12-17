"""scripts/fusion_recalculada.py reproduce el caso #2396 (ADR 0010, «Estado 17/12»).

Repo git temporal: la base tiene qa/a.mjs con el helper; la PR añade un test que recorre qa/ y exige el helper (pasa
sobre su base); main añade después qa/b.mjs sin helper. La fusión recalculada debe elegir ese test y fallar; con main
sin avanzar, o con un main que cumple el helper, debe pasar.
"""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fusion_recalculada as fr  # noqa: E402

TEST_REPO_COMPLETO = '''from pathlib import Path

def test_todo_qa_usa_el_helper():
    sin = [p.name for p in Path('qa').glob('*.mjs') if 'salida-qa' not in p.read_text(encoding='utf-8')]
    assert not sin, sin
'''


def _git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@t', *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo, ruta, texto, mensaje):
    f = Path(repo) / ruta
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texto, encoding='utf-8')
    _git(repo, 'add', '-A')
    _git(repo, 'commit', '-q', '-m', mensaje)
    return _git(repo, 'rev-parse', 'HEAD')


class FusionRecalculada(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / 'repo'
        self.repo.mkdir()
        _git(self.repo, 'init', '-q', '-b', 'main')
        self.base = _commit(self.repo, 'qa/a.mjs', "import 'salida-qa';\n", 'base')
        _git(self.repo, 'checkout', '-q', '-b', 'pr')
        self.cabeza = _commit(self.repo, 'tests/test_qa_helper.py', TEST_REPO_COMPLETO, 'pr: test de repo completo')
        _git(self.repo, 'checkout', '-q', 'main')

    def tearDown(self):
        self._tmp.cleanup()

    def test_congelada_pasa_y_main_actual_falla(self):
        # Fusión congelada (main = base): el test pasa.
        res = fr.fusion_recalculada(self.repo, self.cabeza, self.base, 'main')
        self.assertEqual(res['estado'], 'pasa', res)
        self.assertFalse(res['main_avanzo'])
        # main avanza con un script sin helper (el caso #2340/#2343/#2351): la misma PR ahora rompe.
        _commit(self.repo, 'qa/b.mjs', "console.log('sin helper');\n", 'main: script nuevo sin helper')
        res = fr.fusion_recalculada(self.repo, self.cabeza, self.base, 'main')
        self.assertEqual(res['estado'], 'falla', res)
        self.assertTrue(res['main_avanzo'])
        self.assertEqual(res['tests_pr'], ['tests/test_qa_helper.py'])
        self.assertIn('b.mjs', res['detalle'])

    def test_main_que_cumple_el_helper_pasa(self):
        _commit(self.repo, 'qa/b.mjs', "import 'salida-qa';\n", 'main: script con helper')
        res = fr.fusion_recalculada(self.repo, self.cabeza, self.base, 'main')
        self.assertEqual(res['estado'], 'pasa', res)

    def test_tests_cambiados_con_tildes_y_espacios(self):
        ruta = 'tests/test_ñandú con espacio.py'
        cabeza = _commit(self.repo, ruta, 'def test_ok():\n    pass\n', 'test con ruta acentuada')
        self.assertEqual(fr.tests_cambiados(self.repo, self.base, cabeza), [ruta])

    def test_conflicto_se_avisa_y_no_deja_worktrees(self):
        _commit(self.repo, 'tests/test_qa_helper.py', 'def test_otro():\n    pass\n', 'main: mismo fichero')
        res = fr.fusion_recalculada(self.repo, self.cabeza, self.base, 'main')
        self.assertEqual(res['estado'], 'conflicto', res)
        self.assertEqual(_git(self.repo, 'worktree', 'list').count('\n'), 0)

    def test_test_nuevo_en_main_contra_fichero_de_la_pr(self):
        # El otro sentido: main trae el test de repo completo y la PR añade un script sin helper.
        _git(self.repo, 'checkout', '-q', '-b', 'pr2')
        cabeza2 = _commit(self.repo, 'qa/c.mjs', "console.log('sin helper');\n", 'pr2: script sin helper')
        _git(self.repo, 'checkout', '-q', 'main')
        _commit(self.repo, 'tests/test_qa_helper.py', TEST_REPO_COMPLETO, 'main: test de repo completo')
        res = fr.fusion_recalculada(self.repo, cabeza2, self.base, 'main')
        self.assertEqual(res['estado'], 'falla', res)
        self.assertEqual(res['tests_main'], ['tests/test_qa_helper.py'])


class EntradasInvalidas(unittest.TestCase):
    def _cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            codigo = fr.main_cli(list(argv))
        return codigo, out.getvalue()

    def test_pr_no_numerica_es_error_controlado(self):
        for malo in ('abc', '12;rm', '-1', '0', '1 2', ''):
            codigo, salida = self._cli(malo)
            self.assertEqual(codigo, 2, malo)
            self.assertIn('número de PR no válido', salida)

    def test_main_que_empieza_por_guion_es_error_controlado(self):
        codigo, salida = self._cli('5', '--main=--upload-pack=x')
        self.assertEqual(codigo, 2)
        self.assertIn('no válida', salida)

    def test_refs_con_guion_inicial_se_rechazan(self):
        with self.assertRaises(RuntimeError):
            fr.fusion_recalculada('.', '--evil', 'abc', 'main')
        with self.assertRaises(RuntimeError):
            fr._resolver_pr('.', 7, '-origin/main')

    def test_salida_con_acentos(self):
        codigo, salida = self._cli('x')
        self.assertEqual(codigo, 2)
        self.assertIn('válido', salida)  # tilde intacta en la salida (stdout reconfigurado a UTF-8)


if __name__ == '__main__':
    unittest.main()
