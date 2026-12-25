"""La tarea conserva sus rutas y nunca usa los puertos de otros servicios."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import textos_web_carriles as carriles
import copilot_web


class CarrilesTests(unittest.TestCase):
    def test_grouping_preserves_both_workers_paths_and_direction(self):
        args = SimpleNamespace(base=Path('servicio'), agrupar_autor=True, batch=20)
        self.assertEqual([x[2] for x in carriles.CARRILES], [9267, 9239, 9264])
        for name, provider, port, reverse in carriles.CARRILES:
            command = carriles.orden(args, name, provider, port, reverse)
            for flag, expected in [('--puerto', str(port)), ('--proveedor', provider),
                                   ('--batch', str(carriles.lote(args, name))), ('--out', str(args.base / 'out')),
                                   ('--estado', str(args.base / (name + '-state.json'))),
                                   ('--perfil', str(carriles.PERFILES.get(name, args.base / ('perfil-' + name))))]:
                self.assertEqual(command[command.index(flag) + 1], expected)
            self.assertIn('--agrupar-autor', command)
            self.assertEqual('--desde-final' in command, reverse)

    def test_default_does_not_activate_grouping(self):
        args = SimpleNamespace(base=Path('servicio'), agrupar_autor=False, batch=None)
        command = carriles.orden(args, *carriles.CARRILES[1])
        self.assertNotIn('--agrupar-autor', command)
        self.assertNotIn('--batch', command)

    def test_lote_respeta_el_tope_de_cada_carril(self):
        grande = SimpleNamespace(batch=20)
        self.assertEqual(carriles.lote(grande, 'copilot'), 6)
        self.assertNotIn('copilot2', carriles.LOTE_MAX)
        self.assertLessEqual(copilot_web.ESPACIO_ENVIOS_S, 30)
        self.assertEqual(carriles.lote(grande, 'gemini'), 5)
        self.assertEqual(carriles.lote(grande, 'meta'), 20)
        self.assertEqual(carriles.lote(SimpleNamespace(batch=1), 'gemini'), 1)
        self.assertEqual(carriles.lote(SimpleNamespace(batch=None), 'copilot'), 6)
        self.assertIsNone(carriles.lote(SimpleNamespace(batch=None), 'meta'))

    def test_existing_service_lock_does_not_launch_a_duplicate(self):
        with patch.object(carriles, 'servir', side_effect=BlockingIOError) as serve:
            self.assertEqual(carriles.main(['--base', 'servicio', '--agrupar-autor', '--batch', '20']), 0)
            self.assertEqual(serve.call_args.args[0].batch, 20)
            self.assertEqual(serve.call_args.args[0].out, carriles.SALIDA_PUBLICADA)

    def test_lanes_write_where_publication_reads_by_default(self):
        args = SimpleNamespace(base=Path('servicio'), agrupar_autor=False, batch=None, out=carriles.SALIDA_PUBLICADA)
        command = carriles.orden(args, *carriles.CARRILES[0])
        self.assertEqual(command[command.index('--out') + 1], str(carriles.SALIDA_PUBLICADA))

    def test_los_carriles_arrancan_escalonados(self):
        # 22/12: los cuatro a la vez cargaban el catálogo y la cola a la misma hora y dejaban el equipo sin RAM.
        import contextlib
        import tempfile
        eventos = []
        vivo = SimpleNamespace(pid=1, poll=lambda: 0)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(carriles, 'file_lock', lambda *a, **k: contextlib.nullcontext()), \
                patch.object(carriles, 'ACTUALIZAR_ARBOL', lambda root: eventos.append('arbol')), \
                patch.object(carriles.subprocess, 'check_output', return_value=''), \
                patch.object(carriles.subprocess, 'run'), \
                patch.object(carriles.subprocess, 'Popen', side_effect=lambda cmd, **k: eventos.append('lanza') or vivo), \
                patch.object(carriles.time, 'sleep', side_effect=lambda s: eventos.append(s)):
            args = SimpleNamespace(base=Path(tmp), agrupar_autor=False, batch=None, out=Path(tmp) / 'out')
            carriles.servir(args)
        esperado = ['arbol', 'lanza']
        for _ in carriles.CARRILES[1:]:
            esperado += [carriles.ESCALON_S, 'lanza']
        self.assertEqual(eventos, esperado)
        self.assertGreaterEqual(carriles.ESCALON_S, 60)


if __name__ == '__main__':
    unittest.main()
