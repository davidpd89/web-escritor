"""Los selectores de CI miden lo que aporta la PR, no lo que avanzó main desde que se abrió la rama (16/12/2026).

`ci-plan.yml` y los pasos `changes` reciben BASE_SHA = punta de main al llegar el evento y HEAD_SHA = cabeza de la PR.
Con `git diff base head` (dos puntos) los cambios de main posteriores a la rama contaban como de la PR: en 7 días,
PR de solo `.ci/*.md` (#2309, #2312, #2313) lanzaron reflow, Pa11y y Lighthouse completos porque main había tocado
CSS y páginas. `ci_content_lane.py` ya usaba tres puntos; aquí se exige lo mismo a los otros tres.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import ci_relevante  # noqa: E402


def _load(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo, ruta, texto, msg):
    p = Path(repo) / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding='utf-8')
    _git(repo, 'add', ruta)
    _git(repo, 'commit', '-qm', msg)
    return _git(repo, 'rev-parse', 'HEAD')


class DiffTresPuntos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.repo = self.tmp.name
        _git(r, 'init', '-q', '-b', 'main')
        _git(r, 'config', 'user.email', 'ci@example.invalid')
        _git(r, 'config', 'user.name', 'ci')
        _commit(r, 'index.html', '<p>0</p>', 'base')
        _git(r, 'checkout', '-qb', 'docs')
        self.head = _commit(r, '.ci/informe.md', '# informe', 'solo docs')
        _git(r, 'checkout', '-q', 'main')
        _commit(r, 'assets/site.css', 'a{}', 'main avanza: CSS de otra PR')
        self.base = _commit(r, 'index.html', '<p>1</p>', 'main avanza: página')

    def tearDown(self):
        self.tmp.cleanup()

    def test_ci_plan_solo_ve_la_pr(self):
        ci_plan = _load('ci_plan_tres_puntos', 'ci_plan.py')
        ci_plan.ROOT = Path(self.repo)
        self.assertEqual(ci_plan.changed_files(self.base, self.head), ['.ci/informe.md'])

    def test_ci_select_reflow_solo_ve_la_pr(self):
        sel = _load('ci_select_reflow_tres_puntos', 'ci-select-reflow.py')
        antes = os.getcwd()
        os.chdir(self.repo)  # usa el repo del directorio actual (cwd=None), como en el runner
        try:
            self.assertEqual(sel.changed_files(self.base, self.head), ['.ci/informe.md'])
        finally:
            os.chdir(antes)

    def test_ci_relevante_no_cuenta_lo_que_avanzo_main(self):
        def run(args, **kw):
            return subprocess.run(args, cwd=self.repo, **kw)
        es, motivo = ci_relevante.relevante(self.base, self.head, r'\.html$|^assets/', run=run)
        self.assertFalse(es, motivo)
        es, _ = ci_relevante.relevante(self.base, self.head, r'^\.ci/', run=run)
        self.assertTrue(es)


if __name__ == '__main__':
    unittest.main()
