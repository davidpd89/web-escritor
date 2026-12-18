"""Regresion: la salida de tasklist/netstat en cp850/cp1252 no es UTF-8 y no debe lanzar UnicodeDecodeError."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import salida_windows as sw  # noqa: E402


class SalidaWindows(unittest.TestCase):
    def test_bytes_no_utf8(self):
        for enc in ('cp850', 'cp1252'):
            datos = 'INFORMACIÓN: no hay tareas en ejecución'.encode(enc)
            with self.assertRaises(UnicodeDecodeError):
                datos.decode('utf-8')
            self.assertIn('INFORMACI', sw.decodificar(datos, enc))
        self.assertIsInstance(sw.decodificar(b'\xd3\xff\x81'), str)

    def test_salida_comando_y_pid(self):
        falso = subprocess.CompletedProcess([], 0, 'INFORMACIÓN: sin tareas\n"python.exe","123"'.encode('cp850'), b'')
        with mock.patch.object(sw.subprocess, 'run', return_value=falso) as run:
            self.assertTrue(sw.pid_en_tasklist(123))
            self.assertFalse(sw.pid_en_tasklist(999))
            self.assertFalse(run.call_args.kwargs.get('text', False))


if __name__ == '__main__':
    unittest.main()
