"""Una limpieza cortada a mitad de `worktree remove` no deja carpetas huérfanas para siempre (29/12)."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('worktrees_resto', ROOT / 'scripts/worktrees.py')
wt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wt)


class RestoCortado(unittest.TestCase):
    def test_lo_apuntado_antes_de_quitar_se_borra_en_la_pasada_siguiente(self):
        with tempfile.TemporaryDirectory() as tmp:
            a_medias, entero = Path(tmp) / 'a-medias', Path(tmp) / 'entero'
            for path in (a_medias, entero):
                path.mkdir()
                (path / 'fichero.txt').write_text('x', encoding='utf-8')
            (entero / '.git').write_text('gitdir: x', encoding='utf-8')
            with mock.patch.object(wt, 'RESTOS', Path(tmp) / 'restos.txt'):
                wt.anotar_resto(a_medias)
                wt.anotar_resto(entero)
                wt.limpiar_restos([], True, '')
            self.assertFalse(a_medias.exists())
            self.assertTrue(entero.exists(), 'con .git sigue siendo un worktree: no se toca')


if __name__ == '__main__':
    unittest.main()
