"""26/12 (run 51970588339): fusionar un cambio de Actions a mitad de la carga la tumbaba al guardar («refusing to allow a
GitHub App to create or update workflow»). El guardado reaplica sus datos sobre el main de ahora."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_workflow', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

RECHAZO = ('git push x falló: ! [remote rejected] (refusing to allow a GitHub App to create or update workflow '
           '`.github/workflows/x.yml` without `workflows` permission)')


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()


class WorkflowCambiadoDuranteLaCarga(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.origen, self.carga = Path(tmp.name) / 'origen', Path(tmp.name) / 'carga'
        self.origen.mkdir()
        git(self.origen, 'init', '-q', '-b', 'main')
        for clave, valor in (('user.name', 'x'), ('user.email', 'x@example.com'), ('core.autocrlf', 'false')):
            git(self.origen, 'config', clave, valor)
        self.escribe(self.origen, 'flujo.yml', 'viejo')
        self.escribe(self.origen, 'data.json', 'antes')
        git(self.origen, 'add', '-A')
        git(self.origen, 'commit', '-qm', 'base')
        git(self.origen.parent, 'clone', '-q', str(self.origen), str(self.carga))
        for clave, valor in (('user.name', 'x'), ('user.email', 'x@example.com'), ('core.autocrlf', 'false')):
            git(self.carga, 'config', clave, valor)
        self.escribe(self.origen, 'flujo.yml', 'nuevo')
        git(self.origen, 'commit', '-qam', 'cambia un workflow')

    @staticmethod
    def escribe(donde, nombre, texto):
        (donde / nombre).write_text(texto, encoding='utf-8')

    def guarda(self, fallo):
        self.escribe(self.carga, 'data.json', 'despues')
        git(self.carga, 'add', '-A')
        tree, subidas = git(self.carga, 'write-tree'), []

        def push(ref, root=None):
            subidas.append(ref)
            if len(subidas) == 1:
                raise RuntimeError(fallo)
        with mock.patch.object(refresh, 'arbol_de_fuentes', lambda root: tree), mock.patch.object(refresh, 'push', push), \
                mock.patch.object(refresh.cover_store, 'flush', lambda *a: None), mock.patch.object(refresh, 'bot_identity', lambda root: None):
            rama = refresh.save_checkpoint('2026-12-26', root=self.carga, branch='automation/reading-datos-x')
        return rama, subidas

    def test_reaplica_los_datos_sobre_el_main_de_ahora(self):
        rama, subidas = self.guarda(RECHAZO)
        self.assertEqual(rama, 'automation/reading-datos-x')
        commit = subidas[1].lstrip('+').split(':')[0]
        self.assertEqual(git(self.carga, 'show', commit + ':flujo.yml'), 'nuevo')
        self.assertEqual(git(self.carga, 'show', commit + ':data.json'), 'despues')
        self.assertEqual(git(self.carga, 'rev-parse', commit + '^'), git(self.origen, 'rev-parse', 'main'))
        self.assertEqual(git(self.carga, 'diff', '--name-only', commit + '^', commit), 'data.json')

    def test_otro_fallo_de_red_sigue_siendo_un_fallo(self):
        with self.assertRaises(RuntimeError):
            self.guarda('git push x falló: sin terminar tras 600s')


if __name__ == '__main__':
    unittest.main()
