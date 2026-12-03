"""Limpieza del disco: solo temporales desechables, viejos y que ningún proceso vivo usa."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import limpieza_disco as ld  # noqa: E402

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


if __name__ == '__main__':
    unittest.main()
