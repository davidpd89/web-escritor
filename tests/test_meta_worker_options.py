"""Configuración de un segundo supervisor: estado, perfil y reinicios independientes."""
import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import meta_bucle as bucle
import meta_web

spec = importlib.util.spec_from_file_location('reading_texts_options', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)


class WorkerOptions(unittest.TestCase):
    def test_explicit_state_is_loaded_instead_of_another_workers_state(self):
        for path in (Path('worker-9229.json'), Path('worker-9265.json')):
            args = SimpleNamespace(proveedor='meta', estado=path, hours=0, meta_port=9229)
            with mock.patch.object(texts, 'read_json', return_value={}) as read, \
                 mock.patch.object(texts.catalogue_store, 'load', return_value={}), \
                 mock.patch.object(texts.catalogue, 'index_categories'), \
                 mock.patch.object(meta_web, 'make_send', return_value=SimpleNamespace(origen='meta-web')):
                texts.loop(args)
            read.assert_called_once_with(path, None)

    def test_launch_forwards_state_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            launch = mock.Mock(return_value=SimpleNamespace(poll=lambda: 0, returncode=0))
            self.assertEqual(bucle.tanda(1, 9229, popen=launch, registro=root / 'worker.log',
                                        salida=root / 'out', estado=root / 'state.json'), 0)
            command = launch.call_args.args[0]
            self.assertEqual(command[command.index('--meta-port') + 1], '9229')
            self.assertEqual(command[command.index('--estado') + 1], str(root / 'state.json'))
            self.assertEqual(command[command.index('--out') + 1], str(root / 'out'))

    def test_custom_profile_is_used_for_launch_and_profile_cleanup(self):
        with mock.patch.dict(os.environ, {'META_EDGE_PROFILE': 'C:/Temp/test-worker-9229'}):
            expected = os.path.abspath('C:/Temp/test-worker-9229')
            self.assertEqual(meta_web.perfil(9229), expected)
            self.assertIn('--user-data-dir=' + expected, meta_web.edge_args(9229))
            if os.name == 'nt':
                execute = mock.Mock(return_value=SimpleNamespace(stdout='123'))
                self.assertEqual(meta_web.matar_perfil(9229, ejecutar=execute), ['123'])
                self.assertIn('--user-data-dir=' + os.path.normcase(expected), execute.call_args.args[0][-1])

    def test_grouped_batch_reaches_the_meta_driver_without_changing_defaults(self):
        self.assertNotIn('--batch', bucle.orden_tanda(1, 9239))
        self.assertNotIn('--agrupar-autor', bucle.orden_tanda(1, 9239))
        with tempfile.TemporaryDirectory() as tmp:
            launch = mock.Mock(return_value=SimpleNamespace(poll=lambda: 0, returncode=0))
            self.assertEqual(bucle.tanda(1, 9239, popen=launch, registro=Path(tmp) / 'worker.log',
                                        agrupar_autor=True, batch=10), 0)
            command = launch.call_args.args[0]
            self.assertIn('--agrupar-autor', command)
            self.assertEqual(command[command.index('--batch') + 1], '10')

    def test_supervisor_restart_preserves_all_worker_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'worker.json'
            output, profile = Path(tmp) / 'out', Path(tmp) / 'profile'
            stream = io.StringIO()
            with mock.patch.object(sys, 'stdout'), mock.patch.object(sys, 'stderr'), \
                 mock.patch.object(bucle, 'open', return_value=stream, create=True) as opened, \
                 mock.patch.object(bucle, 'otro_vivo', return_value=False), \
                 mock.patch.object(bucle, 'refrescar_arbol'), \
                 mock.patch.object(bucle, 'huella', side_effect=['old', 'new']), \
                 mock.patch.object(bucle.subprocess, 'call', return_value=0) as restart, \
                 mock.patch.dict(os.environ, {}, clear=False):
                self.assertEqual(bucle.main(['--puerto', '9229', '--estado', str(state), '--out', str(output),
                                             '--perfil', str(profile), '--una-tanda',
                                             '--agrupar-autor', '--batch', '20']), 0)
                env = restart.call_args.kwargs['env']
                self.assertEqual(env['META_PUERTO'], '9229')
                self.assertEqual(env['META_ESTADO'], str(state.resolve()))
                self.assertEqual(env['META_OUT'], str(output.resolve()))
                self.assertEqual(env['META_EDGE_PROFILE'], str(profile.resolve()))
                self.assertEqual(env['META_AGRUPAR_AUTOR'], '1')
                self.assertEqual(env['META_BATCH'], '20')
                self.assertIn('--una-tanda', restart.call_args.args[0])
                self.assertEqual(opened.call_args.args[0], Path(str(state) + '.log'))
            self.assertTrue(Path(str(state) + '.pid').exists())

    def test_relative_output_stays_in_the_same_directory_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path.cwd()
            try:
                os.chdir(tmp)
                expected = (Path(tmp) / 'relative-output').resolve()
                with mock.patch.object(sys, 'stdout'), mock.patch.object(sys, 'stderr'), \
                     mock.patch.object(bucle, 'open', return_value=io.StringIO(), create=True), \
                     mock.patch.object(bucle, 'otro_vivo', return_value=False), \
                     mock.patch.object(bucle, 'refrescar_arbol'), \
                     mock.patch.object(bucle, 'huella', side_effect=['old', 'old', 'new']), \
                     mock.patch.object(bucle, 'tanda', return_value=0) as batch, \
                     mock.patch.object(bucle.subprocess, 'call', return_value=0) as restart:
                    bucle.main(['--puerto', '9229', '--out', 'relative-output',
                                '--estado', str(Path(tmp) / 'state.json')])
                self.assertEqual(batch.call_args.kwargs['salida'], expected)
                self.assertEqual(restart.call_args.kwargs['env']['META_OUT'], str(expected))
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
