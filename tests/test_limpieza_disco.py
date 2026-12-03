"""Limpieza del disco: solo temporales desechables, viejos y que ningún proceso vivo usa."""
import os
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import limpieza_disco as ld  # noqa: E402
import worktrees as wt  # noqa: E402

DIA = 86400


def envejecer(path, segundos):
    t = time.time() - segundos
    for base, dirs, files in os.walk(path) if path.is_dir() else [(str(path.parent), [], [path.name])]:
        for name in files + dirs:
            os.utime(os.path.join(base, name), (t, t))
    os.utime(path, (t, t))


class CandidatosTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.temp = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def carpeta(self, rel, edad):
        path = self.temp / rel
        path.mkdir(parents=True)
        (path / 'f.bin').write_bytes(b'x' * 10)
        envejecer(path, edad)
        return path

    def nombres(self, procesos='python.exe algo'):
        return sorted(p.name for p in ld.candidatos(self.temp, 24, procesos))

    def test_perfil_viejo_y_sin_uso_se_borra(self):
        self.carpeta('scoped_dir1_2', 2 * DIA)
        self.assertEqual(self.nombres(), ['scoped_dir1_2'])

    def test_lo_reciente_se_conserva(self):
        self.carpeta('scoped_dir1_2', 3600)
        self.assertEqual(self.nombres(), [])

    def test_un_fichero_reciente_dentro_protege_la_carpeta(self):
        path = self.carpeta('tmpabc', 3 * DIA)
        (path / 'nuevo').write_text('vivo')
        self.assertEqual(self.nombres(), [])

    def test_perfil_en_uso_nunca_se_toca(self):
        self.carpeta('scoped_dir9_9', 5 * DIA)
        self.assertEqual(self.nombres(procesos='msedge.exe --user-data-dir=c:\\temp\\scoped_dir9_9'), [])

    def test_sin_lista_de_procesos_no_se_borran_carpetas(self):
        self.carpeta('scoped_dir1_2', 5 * DIA)
        self.assertEqual(self.nombres(procesos=''), [])

    def test_perfiles_con_nombre_propio_quedan(self):
        self.carpeta('edge-mini-9263', 30 * DIA)
        self.carpeta('vscode-stable-user-x64', 30 * DIA)
        self.assertEqual(self.nombres(), [])

    def test_sesiones_viejas_de_claude(self):
        self.carpeta('claude/proyecto/sesion-vieja', 3 * DIA)
        self.carpeta('claude/proyecto/sesion-viva', 60)
        self.assertEqual(self.nombres(), ['sesion-vieja'])

    def test_borrar_quita_la_carpeta(self):
        path = self.carpeta('tmpzz', 2 * DIA)
        self.assertTrue(ld.borrar(path))
        self.assertFalse(path.exists())


class RestosTest(unittest.TestCase):
    """`git worktree remove` en Windows deja node_modules: el resto se borra o se reintenta, nunca uno vivo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.viejo = wt.RESTOS
        wt.RESTOS = self.base / 'restos.txt'

    def tearDown(self):
        wt.RESTOS = self.viejo
        self.tmp.cleanup()

    def resto(self, nombre, con_git=False):
        path = self.base / nombre
        (path / 'node_modules' / 'a' / 'b').mkdir(parents=True)
        (path / 'node_modules' / 'a' / 'b' / 'x.js').write_text('x')
        os.chmod(path / 'node_modules' / 'a' / 'b' / 'x.js', 0o444)  # solo lectura, como deja npm a veces
        if con_git:
            (path / '.git').write_text('gitdir: otra')
        return path

    def test_resto_huerfano_se_borra_aunque_sea_solo_lectura(self):
        path = self.resto('ash-x')
        wt.limpiar_restos([path], borrar=True, procesos='')
        self.assertFalse(path.exists())
        self.assertFalse(wt.RESTOS.exists())

    def test_resto_en_uso_o_con_git_se_aplaza(self):
        vivo, repo = self.resto('wt-vivo'), self.resto('wt-repo', con_git=True)
        wt.limpiar_restos([vivo, repo], borrar=True, procesos=f'node {vivo}'.lower().replace(os.sep, '/'))
        self.assertTrue(vivo.exists() and repo.exists())
        self.assertEqual(len(wt.RESTOS.read_text(encoding='utf-8').split()), 2)

    def test_sin_lista_de_procesos_no_se_borra_nada(self):
        path = self.resto('ash-y')
        wt.limpiar_restos([path], borrar=True, procesos=None)
        self.assertTrue(path.exists())

    def test_pendiente_de_la_pasada_anterior_se_reintenta(self):
        path = self.resto('ash-z')
        wt.RESTOS.write_text(str(path) + chr(10), encoding='utf-8')
        wt.limpiar_restos([], borrar=True, procesos='')
        self.assertFalse(path.exists())

    def test_informe_no_borra(self):
        path = self.resto('ash-w')
        wt.limpiar_restos([path], borrar=False, procesos='')
        self.assertTrue(path.exists())


class SlugTest(unittest.TestCase):
    def test_remotos_https_y_ssh(self):
        for url in ('https://github.com/o/r.git', 'git@github.com:o/r.git', 'https://github.com/o/r'):
            with unittest.mock.patch.object(wt, 'git', return_value=unittest.mock.Mock(stdout=url + chr(10))):
                self.assertEqual(wt.slug(Path('.')), 'o/r')


if __name__ == '__main__':
    unittest.main()
