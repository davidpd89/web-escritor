"""El lanzador conserva el reparto y cierra su Edge incluso si el hijo falla."""
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import textos_web_bucle as bucle


def args():
    return SimpleNamespace(proveedor='gemini-web', puerto=9229, perfil=Path('perfil-propio').resolve(),
                           estado=Path('state.json'), out=Path('out'), horas=1, parte='1/2', desde_final=True)


class WebLauncherTests(unittest.TestCase):
    def test_command_preserves_partition_state_and_web_provider(self):
        value = args()
        command = bucle.orden(value)
        for flag, expected in [('--proveedor', 'gemini-web'), ('--port', '9229'),
                               ('--estado', 'state.json'), ('--out', 'out'), ('--parte', '1/2')]:
            self.assertEqual(command[command.index(flag) + 1], expected)
        self.assertIn('--desde-final', command)

    def test_occupied_port_is_never_adopted_or_closed(self):
        with patch.object(bucle.meta_web, 'puerto_abierto', return_value=True), \
             patch.object(bucle.subprocess, 'Popen') as launch, \
             patch.object(bucle.meta_web, 'matar_perfil') as close:
            with self.assertRaises(RuntimeError):
                bucle.tanda(args())
        launch.assert_not_called()
        close.assert_not_called()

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
        execute.assert_called_once_with(['taskkill', '/PID', '123', '/T', '/F'], capture_output=True)
        browser.wait.assert_called_once_with(timeout=30)
        close.assert_called_once_with(9229)


if __name__ == '__main__':
    unittest.main()
