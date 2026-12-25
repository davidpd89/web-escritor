"""El lector de Amazon no deja bucle.log retenido por hijos huérfanos y su lanzador no muere en silencio (23/12).

Al matar reading-amazon-audit.py quedaban el Edge 9275 y los spawn_main del barrido con el handle de bucle.log
heredado; el `>> bucle.log` de amazon-edge.cmd fallaba y la tarea devolvía 1 sin una línea en el log.
"""
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))


def llamadas_popen(path):
    arbol = ast.parse(path.read_text(encoding='utf-8'))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Call) and getattr(nodo.func, 'attr', getattr(nodo.func, 'id', '')) == 'Popen':
            yield nodo, {k.arg: ast.unparse(k.value) for k in nodo.keywords}


class PopenSinHerencia(unittest.TestCase):
    def test_popen_del_lector_no_heredan_el_log(self):
        vistos = 0
        for nombre in ('amazon_edge.py', 'reading-amazon-audit.py', 'amazon_barrido.py'):
            for nodo, kw in llamadas_popen(SCRIPTS / nombre):
                vistos += 1
                with self.subTest(nombre=nombre, linea=nodo.lineno):
                    self.assertEqual(kw.get('stdin'), 'subprocess.DEVNULL')
                    self.assertEqual(kw.get('close_fds'), 'True')
                    for flujo in ('stdout', 'stderr'):
                        self.assertIn(flujo, kw, f'{flujo} heredaría bucle.log')
        self.assertGreaterEqual(vistos, 2)

    def test_edge_desligado_y_con_devnull(self):
        kws = [kw for _, kw in llamadas_popen(SCRIPTS / 'amazon_edge.py')]
        self.assertEqual(len(kws), 1)
        kw = kws[0]
        self.assertEqual((kw['stdout'], kw['stderr']), ('subprocess.DEVNULL', 'subprocess.DEVNULL'))
        texto = (SCRIPTS / 'amazon_edge.py').read_text(encoding='utf-8')
        self.assertIn("'DETACHED_PROCESS'", texto)
        self.assertIn("'CREATE_NEW_PROCESS_GROUP'", texto)

    def test_trabajadores_del_barrido_sueltan_la_salida(self):
        texto = (SCRIPTS / 'amazon_barrido.py').read_text(encoding='utf-8')
        self.assertIn('mp.Process(target=trabajador_proceso,', texto)
        self.assertNotIn('mp.Process(target=trabajador,', texto)
        import amazon_barrido
        codigo = ('import os, sys; sys.path.insert(0, sys.argv[1]); import amazon_barrido as ab; '
                  'print("antes", flush=True); ab.soltar_salida_heredada(); print("despues", flush=True)')
        r = subprocess.run([sys.executable, '-c', codigo, str(SCRIPTS)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ['antes'])
        self.assertTrue(callable(amazon_barrido.trabajador_proceso))

    def test_pid_del_lector_queda_apuntado(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('reading_amazon_audit_t', SCRIPTS / 'reading-amazon-audit.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'sub' / 'lector.pids'
            for pid in range(1, 60):
                mod.anotar_pid_lector(path, pid=pid, guardar=50)
            self.assertEqual(path.read_text(encoding='utf-8').split(), [str(p) for p in range(10, 60)])
        self.assertEqual(mod.PIDS_LECTOR, ROOT / '.local/amazon-edge/lector.pids')
        fuente = (SCRIPTS / 'reading-amazon-audit.py').read_text(encoding='utf-8')
        # El PID se apunta antes de arrancar el barrido, haya lo que haya entre medias.
        self.assertLess(fuente.index('        anotar_pid_lector()'), fuente.index('barrido = arrancar_barrido('))


class Lanzador(unittest.TestCase):
    def test_instalador_limpia_antes_de_arrancar(self):
        texto = (SCRIPTS / 'install-amazon-edge-task.ps1').read_text(encoding='utf-8')
        cmd = texto[texto.index('$cmd = @"'):texto.index('"@')]
        limpiar = cmd.index('amazon-edge-limpiar.ps1')
        self.assertLess(limpiar, cmd.index('arranque>> "%LOG%"'))
        self.assertLess(cmd.index('arranque>> "%LOG%"'), cmd.index('reading-amazon-audit.py run'))
        self.assertIn('do set "LOG=%%L"', cmd)
        self.assertIn('|| set "LOG=%RESPALDO%"', cmd)
        self.assertIn('-Puerto 9275', cmd)

    def test_limpieza_solo_toca_restos_propios(self):
        texto = (SCRIPTS / 'amazon-edge-limpiar.ps1').read_text(encoding='utf-8')
        self.assertIn(r'spawn_main\(parent_pid=(\d+)', texto)
        self.assertIn('$lectores -notcontains', texto)
        self.assertIn('--remote-debugging-port=$Puerto', texto)
        self.assertIn("$p.Name -ne 'msedge.exe'", texto)
        self.assertIn('Test-PadreMuerto', texto)
        self.assertIn('pulso.ntfy', texto)

    @unittest.skipUnless(os.name == 'nt' and shutil.which('powershell'), 'solo Windows con PowerShell')
    def test_lector_anterior_vivo_se_cierra_y_lo_ajeno_no(self):
        # 23/12: relanzar la tarea con el lector vivo dejaba dos lectores sobre el mismo Edge y el mismo estado.
        guion = SCRIPTS / 'amazon-edge-limpiar.ps1'
        with tempfile.TemporaryDirectory() as d:
            falso = Path(d) / 'reading-amazon-audit.py'
            falso.write_text('import time\ntime.sleep(300)\n', encoding='utf-8')
            otro = Path(d) / 'otro.py'
            otro.write_text('import time\ntime.sleep(300)\n', encoding='utf-8')
            lector = subprocess.Popen([sys.executable, str(falso), 'run'])
            ajeno = subprocess.Popen([sys.executable, str(otro), 'run'])
            try:
                pids = Path(d) / 'lector.pids'
                pids.write_text(f'{lector.pid}\n{ajeno.pid}\n', encoding='utf-8')
                log = Path(d) / 'bucle.log'
                r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                                    '-File', str(guion), '-Log', str(log), '-Puerto', '1', '-Pids', str(pids),
                                    '-SinAviso'], capture_output=True, text=True, timeout=120)
                self.assertEqual(r.stdout.strip(), str(log), r.stderr)
                self.assertIsNotNone(lector.wait(timeout=30))
                self.assertIsNone(ajeno.poll(), 'cerró un python que no es el lector')
                self.assertIn('lector anterior aun vivo', log.read_text(encoding='utf-8-sig'))
            finally:
                for p in (lector, ajeno):
                    if p.poll() is None:
                        p.kill()
                        p.wait(timeout=30)

    @unittest.skipUnless(os.name == 'nt' and shutil.which('powershell'), 'solo Windows con PowerShell')
    def test_log_bloqueado_usa_otro_y_lo_dice(self):
        import _winapi
        guion = SCRIPTS / 'amazon-edge-limpiar.ps1'
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / 'bucle.log'
            log.write_text('', encoding='utf-8')
            base = ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(guion),
                    '-Log', str(log), '-Puerto', '1', '-Pids', str(Path(d) / 'no.pids'), '-SinAviso']
            libre = subprocess.run(base, capture_output=True, text=True, timeout=120)
            self.assertEqual(libre.stdout.strip(), str(log), libre.stderr)
            h = _winapi.CreateFile(str(log), _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, 0,
                                   _winapi.OPEN_EXISTING, 0, 0)
            try:
                r = subprocess.run(base, capture_output=True, text=True, timeout=120)
            finally:
                _winapi.CloseHandle(h)
            otro = Path(r.stdout.strip())
            self.assertRegex(otro.name, r'^bucle-\d{8}-\d{6}\.log$', r.stderr)
            self.assertEqual(otro.parent, log.parent)
            self.assertIn('bloqueado', otro.read_text(encoding='utf-8-sig'))


if __name__ == '__main__':
    unittest.main()
