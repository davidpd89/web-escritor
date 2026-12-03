"""push_rama: una rama nueva de automatización no cae porque main cambie un workflow entre checkout y push.

El remoto es un repo bare con un hook pre-receive que imita a GitHub con GITHUB_TOKEN: rechaza una rama nueva
cuyo árbol de .github/workflows difiere del main de ese momento (run 47210994559)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import push_rama  # noqa: E402

HOOK = '''#!/bin/sh
while read old new ref; do
  [ "$ref" = refs/heads/main ] && continue
  if ! git diff --quiet refs/heads/main "$new" -- .github/workflows; then
    echo "refusing to allow a GitHub App to create or update workflow \\`.github/workflows/x.yml\\` without \\`workflows\\` permission" >&2
    exit 1
  fi
done
exit 0
'''


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class PushRamaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remoto, self.otro, self.job = base / 'remoto.git', base / 'otro', base / 'job'
        git(base, 'init', '-q', '--bare', '-b', 'main', str(self.remoto))
        hook = self.remoto / 'hooks' / 'pre-receive'
        hook.write_text(HOOK, encoding='utf-8', newline='\n')
        os.chmod(hook, 0o700)  # solo el dueño: lo ejecuta git como el mismo usuario
        git(base, 'clone', '-q', str(self.remoto), str(self.otro))
        self.identidad(self.otro)
        git(self.otro, 'switch', '-q', '-c', 'main')
        (self.otro / '.github' / 'workflows').mkdir(parents=True)
        (self.otro / '.github' / 'workflows' / 'x.yml').write_text('v1\n')
        (self.otro / 'datos.json').write_text('{}\n')
        git(self.otro, 'add', '-A')
        git(self.otro, 'commit', '-q', '-m', 'inicio')
        git(self.otro, 'push', '-q', 'origin', 'main')
        # El job hace checkout superficial de main, como actions/checkout.
        git(base, 'clone', '-q', '--depth=1', 'file://' + self.remoto.as_posix(), str(self.job))
        self.identidad(self.job)

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def identidad(cwd):
        git(cwd, 'config', 'user.name', 'bot')
        git(cwd, 'config', 'user.email', 'bot@example.invalid')

    def commit_del_job(self, ruta='datos.json'):
        (self.job / ruta).write_text('{"radar": 1}\n')
        git(self.job, 'switch', '-q', '-c', 'automation/radar')
        git(self.job, 'commit', '-q', '-am', 'radar')

    def main_cambia_workflow(self, contenido='v2\n', fichero='x.yml'):
        (self.otro / '.github' / 'workflows' / fichero).write_text(contenido)
        git(self.otro, 'commit', '-q', '-am', 'PR que toca un workflow')
        git(self.otro, 'push', '-q', 'origin', 'main')

    def test_sin_cambios_en_main_sube_tal_cual(self):
        self.commit_del_job()
        antes = git(self.job, 'rev-parse', 'HEAD')
        push_rama.empujar('automation/radar', cwd=self.job)
        self.assertEqual(git(self.remoto, 'rev-parse', 'automation/radar'), antes)

    def test_workflow_cambiado_en_main_se_reaplica_y_sube(self):
        self.commit_del_job()
        self.main_cambia_workflow()
        push_rama.empujar('automation/radar', cwd=self.job)
        subida = git(self.remoto, 'rev-parse', 'automation/radar')
        self.assertEqual(git(self.remoto, 'rev-parse', f'{subida}~1'), git(self.remoto, 'rev-parse', 'main'))
        self.assertEqual(git(self.remoto, 'show', f'{subida}:datos.json'), '{"radar": 1}')
        self.assertEqual(git(self.remoto, 'show', f'{subida}:.github/workflows/x.yml'), 'v2')

    def test_commit_propio_que_toca_workflows_falla_sin_reintentar(self):
        (self.job / '.github' / 'workflows' / 'x.yml').write_text('del job\n')
        git(self.job, 'switch', '-q', '-c', 'automation/radar')
        git(self.job, 'commit', '-q', '-am', 'toca workflow')
        with self.assertRaisesRegex(RuntimeError, 'toca .github/workflows'):
            push_rama.empujar('automation/radar', cwd=self.job)

    def test_otro_rechazo_no_se_disfraza(self):
        self.commit_del_job()
        with self.assertRaisesRegex(RuntimeError, 'falló'):
            push_rama.empujar('automation/radar', cwd=self.job, remoto='no-existe')

    def test_choque_al_reaplicar_deja_el_arbol_limpio(self):
        self.commit_del_job()
        (self.otro / 'datos.json').write_text('{"main": 2}\n')
        self.main_cambia_workflow()
        with self.assertRaisesRegex(RuntimeError, 'no se pudo reaplicar'):
            push_rama.empujar('automation/radar', cwd=self.job)
        self.assertEqual(git(self.job, 'status', '--porcelain'), '')
        self.assertEqual(git(self.job, 'branch', '--show-current'), 'automation/radar')


if __name__ == '__main__':
    unittest.main()
