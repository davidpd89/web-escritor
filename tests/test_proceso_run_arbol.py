"""proceso.run: al vencer el tope cae el árbol entero, no solo el hijo directo (22/12/2026: diez `git fetch` huérfanos)."""
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts' / 'ci'))
import proceso  # noqa: E402

NIETO = ("import subprocess, sys, time\n"
         "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
         "print(p.pid, flush=True)\n"
         "time.sleep(60)\n")


def vivo(pid):
    if sys.platform == 'win32':
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        import os
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class ProcesoRun(unittest.TestCase):
    def test_salida_y_codigo_como_subprocess_run(self):
        done = proceso.run([sys.executable, '-c', 'print("hola")'], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, 'hola'))
        with self.assertRaises(subprocess.CalledProcessError):
            proceso.run([sys.executable, '-c', 'raise SystemExit(3)'], check=True, timeout=30)
        eco = proceso.run([sys.executable, '-c', 'import sys; print(sys.stdin.read())'], capture_output=True,
                          input=b'dato', timeout=30)
        self.assertEqual(eco.stdout.strip(), b'dato')

    def test_al_vencer_el_tope_muere_tambien_el_nieto(self):
        out = Path(self.id().rsplit('.', 1)[-1] + '.pid')
        self.addCleanup(out.unlink, missing_ok=True)
        with out.open('w') as f, self.assertRaises(subprocess.TimeoutExpired):
            proceso.run([sys.executable, '-c', NIETO], stdout=f, timeout=3)
        nieto = int(out.read_text().split()[0])
        for _ in range(20):
            if not vivo(nieto):
                break
            time.sleep(0.5)
        self.assertFalse(vivo(nieto), 'el nieto sigue vivo tras vencer el tope')

    def test_esperar_con_plazo_no_llama_a_time_sleep(self):
        # Los tests que parchean time.sleep (pausas de ChatGPT, fallos de noche) cuentan sus llamadas: la espera
        # con plazo no puede sondear con sleep (en POSIX Popen.wait(timeout=) lo hace).
        from unittest import mock
        with mock.patch('time.sleep', side_effect=AssertionError('time.sleep en la espera')):
            done = proceso.run([sys.executable, '-c', 'import os; os.write(1, b"x")'], capture_output=True,
                               timeout=30)
            rc, texto = proceso.ejecutar([sys.executable, '-c', 'print("y")'], plazo=30)
        self.assertEqual((done.returncode, done.stdout), (0, b'x'))
        self.assertEqual((rc, texto.strip()), (0, 'y'))


if __name__ == '__main__':
    unittest.main()
