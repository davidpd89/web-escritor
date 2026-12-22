"""El lanzador conserva el reparto y cierra su Edge incluso si el hijo falla."""
import io
import sys
import os
import subprocess
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import textos_web_bucle as bucle


def args():
    return SimpleNamespace(proveedor='gemini-web', puerto=9229, perfil=Path('perfil-propio').resolve(),
                           estado=Path('state.json'), out=Path('out'), horas=1, parte='1/2', desde_final=True)


class WebLauncherTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'herencia de handles de CREATE_NO_WINDOW en Windows')
    def test_scheduled_grandchild_stdout_and_stderr_reach_redirected_log(self):
        # Dos niveles reales, como pythonw -> lanzador -> driver; no abre Edge ni usa CDP.
        scripts = str(Path(bucle.__file__).resolve().parent)
        worker = "import sys; print('LOTE_STDOUT'); print('FALLO_STDERR', file=sys.stderr)"
        parent = (f'import sys; sys.path.insert(0, {scripts!r}); import textos_web_bucle as b; '
                  f'b.orden = lambda args: [sys.executable, "-u", "-c", {worker!r}]; '
                  'raise SystemExit(b.lanzar_hijo(None).wait(timeout=20))')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'tarea.log'
            with path.open('w', encoding='utf-8') as stream:
                result = subprocess.run([sys.executable, '-u', '-c', parent], stdin=subprocess.DEVNULL,
                                        stdout=stream, stderr=stream, creationflags=subprocess.CREATE_NO_WINDOW,
                                        timeout=30)
            log = path.read_text(encoding='utf-8')
        self.assertEqual(result.returncode, 0, log)
        self.assertIn('LOTE_STDOUT', log)
        self.assertIn('FALLO_STDERR', log)

    def test_command_preserves_partition_state_and_web_provider(self):
        value = args()
        command = bucle.orden(value)
        for flag, expected in [('--proveedor', 'gemini-web'), ('--port', '9229'),
                               ('--estado', 'state.json'), ('--out', 'out'), ('--parte', '1/2')]:
            self.assertIn(f'{flag}={expected}', command)
        self.assertIn('--desde-final', command)
        self.assertIn('--autores-si-vacio', command)  # sin libros, el carril escribe fichas de autor
        # La tarea usa el presupuesto predeterminado del driver; dos minutos era el valor del ensayo.
        self.assertNotIn('--wait-min', command)

    def test_occupied_port_by_another_profile_is_never_adopted(self):
        with patch.object(bucle.meta_web, 'puerto_abierto', return_value=True), \
             patch.object(bucle.subprocess, 'Popen') as launch, \
             patch.object(bucle.meta_web, 'matar_perfil', return_value=[]) as close, \
             patch.object(bucle.time, 'sleep'):
            with self.assertRaises(RuntimeError):
                bucle.tanda(args())
        launch.assert_not_called()
        close.assert_called_once()

    def test_orphan_edge_of_own_profile_is_closed_and_port_freed(self):
        seen = []
        value = args()
        with patch.object(bucle.meta_web, 'puerto_abierto', side_effect=[True, False]), \
             patch.object(bucle.meta_web, 'matar_perfil',
                          side_effect=lambda port: seen.append(bucle.os.environ.get('META_EDGE_PROFILE')) or [123]):
            self.assertTrue(bucle.cerrar_edge_huerfano(value))
        self.assertEqual(seen, [str(value.perfil)])

    def test_orphan_that_does_not_free_the_port_is_reported(self):
        with patch.object(bucle.meta_web, 'puerto_abierto', return_value=True), \
             patch.object(bucle.meta_web, 'matar_perfil', return_value=[123]), \
             patch.object(bucle.time, 'sleep'):
            self.assertFalse(bucle.cerrar_edge_huerfano(args()))

    def test_grouping_is_opt_in_and_explicit_batch_survives_launch(self):
        value = args()
        default = bucle.orden(value)
        self.assertNotIn('--batch', default)
        self.assertNotIn('--agrupar-autor', default)
        value.agrupar_autor, value.batch = True, 30
        grouped = bucle.orden(value)
        self.assertIn('--agrupar-autor', grouped)
        self.assertEqual(grouped[grouped.index('--batch') + 1], '30')

    def test_command_preserves_the_driver_default_wait_budget_used_in_benchmark(self):
        self.assertNotIn('--wait-min', bucle.orden(args()))

    def test_browser_tree_is_closed_when_child_cannot_start(self):
        browser = Mock(pid=123)
        with ExitStack() as stack:
            stack.enter_context(patch.object(bucle.meta_web, 'puerto_abierto', return_value=False))
            stack.enter_context(patch.object(bucle.meta_web, 'edge_responde', return_value=True))
            stack.enter_context(patch.object(bucle.subprocess, 'STARTUPINFO',
                                            return_value=SimpleNamespace(dwFlags=0), create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'STARTF_USESHOWWINDOW', 1, create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'CREATE_NO_WINDOW', 0, create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'Popen', side_effect=[browser, OSError('fallo')]))
            execute = stack.enter_context(patch.object(bucle.subprocess, 'run'))
            close = stack.enter_context(patch.object(bucle.meta_web, 'matar_perfil'))
            with self.assertRaises(OSError):
                bucle.tanda(args())
        execute.assert_called_once_with(['taskkill', '/PID', '123', '/T', '/F'], capture_output=True, timeout=30)
        browser.wait.assert_called_once_with(timeout=30)
        close.assert_called_once_with(9229)

    def run_with_waits(self, child_wait, browser_wait=None, esperar=None):
        browser, child = Mock(pid=123), Mock(pid=456)
        child.wait.side_effect = child_wait
        child.poll.return_value = None if isinstance(child_wait, list) else 0
        browser.wait.side_effect = browser_wait
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'META_EDGE_PROFILE': 'perfil-anterior'}))
            stack.enter_context(patch.object(bucle.meta_web, 'puerto_abierto', return_value=False))
            stack.enter_context(patch.object(bucle.meta_web, 'edge_responde', return_value=True))
            stack.enter_context(patch.object(bucle.subprocess, 'STARTUPINFO',
                                            return_value=SimpleNamespace(dwFlags=0), create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'STARTF_USESHOWWINDOW', 1, create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'CREATE_NO_WINDOW', 0, create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'Popen', side_effect=[browser, child]))
            stack.enter_context(patch.object(bucle.subprocess, 'run'))
            close = stack.enter_context(patch.object(bucle.meta_web, 'matar_perfil'))
            if esperar is not None:
                stack.enter_context(patch.object(bucle, 'esperar_hijo', esperar))
            try:
                result = bucle.tanda(args())
            finally:
                close.assert_called_once_with(9229)
                self.assertEqual(os.environ['META_EDGE_PROFILE'], 'perfil-anterior')
        return result, child

    def test_hung_child_is_bounded_and_browser_is_closed(self):
        esperar = Mock(return_value=124)
        result, child = self.run_with_waits([0], esperar=esperar)
        self.assertEqual(result, 124)
        self.assertEqual(esperar.call_args.args[1], 4020)
        child.wait.assert_called_once_with(timeout=30)

    def test_child_cleanup_timeout_still_closes_browser_and_restores_environment(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_with_waits([subprocess.TimeoutExpired('child', 30)], esperar=Mock(return_value=124))

    def esperar_con_reloj(self, waits, tamanos, plazo_s=4020):
        reloj = [0.0]
        child = Mock()

        def wait(timeout):
            reloj[0] += timeout
            r = waits.pop(0)
            if isinstance(r, BaseException):
                raise r
            return r
        child.wait.side_effect = wait
        medidas = iter(tamanos)
        return bucle.esperar_hijo(child, plazo_s, sin_avance_s=1800, medir=lambda: next(medidas),
                                  clock=lambda: reloj[0], paso_s=60)

    def test_child_that_keeps_writing_is_only_bounded_by_the_tanda(self):
        hung = subprocess.TimeoutExpired('child', 60)
        result = self.esperar_con_reloj([hung] * 100, range(1000))
        self.assertEqual(result, 124)

    def test_child_silent_for_30_minutes_is_cut_before_the_tanda_ends(self):
        hung = subprocess.TimeoutExpired('child', 60)
        with redirect_stdout(io.StringIO()) as out:
            result = self.esperar_con_reloj([hung] * 100, [10] * 1000)
        self.assertEqual(result, 125)
        self.assertIn('30 min', out.getvalue())

    def test_output_that_is_not_a_file_never_counts_as_silence(self):
        hung = subprocess.TimeoutExpired('child', 60)
        result = self.esperar_con_reloj([hung] * 100, [None] * 1000)
        self.assertEqual(result, 124)

    def test_child_exit_code_is_returned_while_waiting(self):
        hung = subprocess.TimeoutExpired('child', 60)
        self.assertEqual(self.esperar_con_reloj([hung, hung, 3], [1, 2, 3, 4]), 3)

    def test_browser_cleanup_timeout_still_runs_profile_cleanup(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_with_waits(lambda **kw: 7, subprocess.TimeoutExpired('edge', 30))

    def test_parte_solo_admite_k_sobre_n_numerico(self):
        self.assertEqual(bucle.parte_valida('01/2'), '1/2')
        for malo in ['--x', '1/2 --refresh', '2/2', 'a/b', '1/2/3', '']:
            with self.assertRaises(bucle.argparse.ArgumentTypeError):
                bucle.parte_valida(malo)

    def tandas_copilot(self, codigos, responde=True):
        """Varias tandas de Copilot con el mismo `vivo`: devuelve (Popen de Edge, taskkill de Edge, matar_perfil)."""
        value = args()
        value.proveedor, value.puerto = 'copilot-web', 9264
        vivo, edges = {}, []

        def popen(cmd, **_k):
            if cmd[0] == bucle.meta_web.EDGE:
                edges.append(Mock(pid=100 + len(edges), poll=Mock(return_value=None)))
                return edges[-1]
            child = Mock(pid=999)
            child.poll.return_value = 0
            return child
        with ExitStack() as stack:
            stack.enter_context(patch.object(bucle.meta_web, 'puerto_abierto', return_value=False))
            stack.enter_context(patch.object(bucle.meta_web, 'edge_responde', return_value=responde))
            stack.enter_context(patch.object(bucle.subprocess, 'STARTUPINFO',
                                            return_value=SimpleNamespace(dwFlags=0), create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'STARTF_USESHOWWINDOW', 1, create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'CREATE_NO_WINDOW', 0, create=True))
            stack.enter_context(patch.object(bucle.subprocess, 'Popen', side_effect=popen))
            run = stack.enter_context(patch.object(bucle.subprocess, 'run'))
            close = stack.enter_context(patch.object(bucle.meta_web, 'matar_perfil'))
            stack.enter_context(patch.object(bucle, 'esperar_hijo', Mock(side_effect=list(codigos))))
            stack.enter_context(redirect_stdout(io.StringIO()))
            for _ in codigos:
                bucle.tanda(value, vivo)
        kills = [c for c in run.call_args_list if c.args[0][2] in {str(e.pid) for e in edges}]
        return edges, kills, close, vivo

    def test_copilot_keeps_its_edge_between_tandas(self):
        edges, kills, close, vivo = self.tandas_copilot([0, 124, 0])
        self.assertEqual(len(edges), 1)  # misma sesión: sin PingID nuevo
        self.assertEqual(kills, [])
        close.assert_not_called()
        self.assertIs(vivo['browser'], edges[0])

    def test_copilot_hung_child_restarts_edge(self):
        edges, kills, close, _ = self.tandas_copilot([125, 0])
        self.assertEqual(len(edges), 2)
        self.assertEqual(len(kills), 1)
        close.assert_called_once_with(9264)

    def test_copilot_edge_that_stops_responding_is_not_kept(self):
        with self.assertRaises(RuntimeError):  # Edge nuevo que no responde: la tanda falla y lo cierra
            self.tandas_copilot([0], responde=False)

    def test_normal_exit_code_is_preserved(self):
        result, _ = self.run_with_waits(lambda **kw: 7)
        self.assertEqual(result, 7)

    def test_copilot_hang_window_covers_one_capped_turn(self):
        import copilot_web  # cada turno de Copilot cabe holgado en la ventana sin avance de su carril
        ventana = bucle.SIN_AVANCE_POR_PROVEEDOR['copilot-web']
        self.assertLess(ventana, bucle.SIN_AVANCE_S)
        self.assertGreaterEqual(ventana, 2 * copilot_web.TURNO_MAX_S)


if __name__ == '__main__':
    unittest.main()
