"""Supervisor del bucle de Meta (11/12): se relanza solo, entra el código nuevo de main y mata lo colgado."""
from pathlib import Path
import importlib.util
import sys
import subprocess
import tempfile
import types
import unittest
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
spec = importlib.util.spec_from_file_location('meta_bucle', RAIZ / 'scripts/meta_bucle.py')
bucle = importlib.util.module_from_spec(spec)
sys.modules['meta_bucle'] = bucle
spec.loader.exec_module(bucle)


class Proceso:
    """Vivo hasta que `vive` se agota; `returncode` cuando termina."""

    def __init__(self, sondeos, codigo=0):
        self.sondeos, self.returncode, self.pid, self.esperado = sondeos, None, 4321, False
        self.codigo = codigo

    def poll(self):
        if self.sondeos <= 0:
            self.returncode = self.codigo
            return self.returncode
        self.sondeos -= 1
        return None

    def wait(self):
        self.esperado = True


class Supervisor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(bucle.os.environ, {'META_CONTROL_DIR': tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def test_espera_creciente_con_tope(self):
        self.assertEqual([bucle.espera_tras_fallo(n) for n in (1, 2, 3, 4, 9)], [60, 120, 300, 600, 600])

    def test_la_tanda_corre_meta_en_la_carpeta_compartida_y_sin_perplexity(self):
        orden = bucle.orden_tanda(1.0, 9265)
        self.assertEqual(orden[orden.index('--proveedor') + 1], 'meta')
        self.assertEqual(orden[orden.index('--meta-port') + 1], '9265')
        self.assertIn('--refresh-data', orden)  # el catálogo de main entra sin reiniciar
        self.assertEqual(Path(orden[orden.index('--out') + 1]), bucle.SALIDA)
        self.assertNotIn('perplexity', ' '.join(orden).lower())

    def test_el_arbol_se_actualiza_a_origin_main_y_un_fallo_no_para_el_bucle(self):
        ordenes = []

        def ejecutar(orden, **kw):
            ordenes.append(orden)
            return types.SimpleNamespace(stdout=str(Path(tempfile.gettempdir()) / 'noexiste'))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(bucle.refrescar_arbol(Path(tmp), ejecutar=ejecutar))
        self.assertIn(['git', 'fetch', '-q', 'origin', 'main'], ordenes)
        self.assertIn(['git', 'checkout', '-q', '--detach', 'origin/main'], ordenes)
        with mock.patch.object(bucle, 'log'):
            self.assertFalse(bucle.refrescar_arbol(RAIZ, ejecutar=mock.Mock(side_effect=OSError('sin git'))))

    def test_index_lock_de_mas_de_una_hora_se_aparta(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / 'index.lock'
            lock.write_text('x')
            ejecutar = mock.Mock(return_value=types.SimpleNamespace(stdout=tmp))
            with mock.patch.object(bucle, 'log'):
                bucle.refrescar_arbol(Path(tmp), ejecutar=ejecutar, ahora_s=lambda: lock.stat().st_mtime + 3601)
            self.assertFalse(lock.exists())
            self.assertTrue((Path(tmp) / 'index.lock.caducado').exists())

    def test_actualiza_arbol_sucio_con_respaldo_y_conserva_salida_no_versionada(self):
        self.actualizar_sucio()

    def test_respalda_indice_y_arbol_aunque_este_ultimo_coincida_con_head(self):
        self.actualizar_sucio(staged='preparado', working='anterior')

    def test_respalda_cambios_solo_preparados_sin_commit_vacio(self):
        self.actualizar_sucio(staged='preparado', working='preparado')

    def actualizar_sucio(self, staged=None, working='cambio local'):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.run(['git', *args], cwd=root, check=True, capture_output=True,
                                      text=True, encoding='utf-8').stdout.strip()
            git('init', '-q')
            git('config', 'user.email', 'test@example.invalid')
            git('config', 'user.name', 'Test')
            source = root / 'script.py'
            source.write_text('anterior')
            git('add', '.')
            git('commit', '-qm', 'base')
            git('branch', 'origin/main')
            source.write_text('fusionado')
            git('commit', '-qam', 'main nuevo')
            git('branch', '-f', 'origin/main')
            git('checkout', '-q', '--detach', 'HEAD~1')
            if staged is not None:
                source.write_text(staged)
                git('add', 'script.py')
            source.write_text(working)
            output = root / 'salida.json'
            output.write_text('resultado no versionado')
            def ejecutar(cmd, **kw):
                if cmd[1] == 'fetch':
                    return subprocess.CompletedProcess(cmd, 0, stdout='')
                return subprocess.run(cmd, **kw)
            with mock.patch.object(bucle, 'log') as log:
                self.assertTrue(bucle.refrescar_arbol(root, ejecutar=ejecutar))
            self.assertEqual(source.read_text(), 'fusionado')
            self.assertEqual(output.read_text(), 'resultado no versionado')
            backup = git('for-each-ref', '--format=%(refname)', 'refs/heads/respaldo/meta-*')
            self.assertTrue(backup)
            self.assertEqual(git('show', f'{backup}:script.py'), working)
            if staged is not None and staged != working:
                self.assertEqual(git('show', f'{backup}~1:script.py'), staged)
            self.assertEqual(git('rev-parse', 'HEAD'), git('rev-parse', 'origin/main'))
            self.assertTrue(any('árbol actualizado' in c.args[0] for c in log.call_args_list))
            self.assertTrue(any(backup.removeprefix('refs/heads/') in c.args[0] for c in log.call_args_list))

    def test_fallo_de_fetch_no_toca_cambios_y_registra_la_fase(self):
        def ejecutar(cmd, **kw):
            if cmd[1] == 'fetch':
                raise subprocess.CalledProcessError(1, cmd, stderr=b'credencial-secreta')
            return types.SimpleNamespace(stdout='noexiste')
        with mock.patch.object(bucle, 'log') as log:
            self.assertFalse(bucle.refrescar_arbol(RAIZ, ejecutar=ejecutar))
        self.assertIn('fetch', log.call_args.args[0])
        self.assertNotIn('credencial', log.call_args.args[0])

    def test_tanda_que_acaba_devuelve_su_codigo(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / 'b.log'
            codigo = bucle.tanda(1.0, 9265, popen=mock.Mock(return_value=Proceso(2, codigo=0)), dormir=lambda s: None,
                                 registro=reg)
        self.assertEqual(codigo, 0)

    def test_proceso_sin_progreso_se_mata_con_su_arbol(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / 'b.log'
            reg.write_text('x')
            t = {'v': 0.0}
            proceso, matar = Proceso(10 ** 6), mock.Mock()

            def dormir(s):
                t['v'] += s * 100  # el registro no cambia: pasa el plazo enseguida
            with mock.patch.object(bucle, 'log'):
                codigo = bucle.tanda(1.0, 9265, popen=mock.Mock(return_value=proceso), dormir=dormir,
                                     reloj=lambda: t['v'], mtime=lambda: 5, matar=matar, registro=reg)
        self.assertIsNone(codigo)
        matar.assert_called_once_with(proceso, 9265)
        self.assertTrue(proceso.esperado)

    def test_proceso_que_escribe_no_se_mata(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / 'b.log'
            t, m = {'v': 0.0}, {'v': 0}
            proceso, matar = Proceso(50, codigo=0), mock.Mock()

            def dormir(s):
                t['v'] += s * 100
                m['v'] += 1  # el registro crece en cada sondeo
            codigo = bucle.tanda(1.0, 9265, popen=mock.Mock(return_value=proceso), dormir=dormir, reloj=lambda: t['v'],
                                 mtime=lambda: m['v'], matar=matar, registro=reg)
        self.assertEqual(codigo, 0)
        matar.assert_not_called()

    def test_matar_arbol_cierra_solo_el_edge_de_su_perfil(self):
        ejecutar = mock.Mock()
        with mock.patch.dict(sys.modules, {'meta_web': mock.Mock()}) as _:
            bucle.matar_arbol(Proceso(0), 9265, ejecutar=ejecutar)
            sys.modules['meta_web'].matar_perfil.assert_called_once_with(9265)
        self.assertEqual(ejecutar.call_args.args[0][:2], ['taskkill', '/PID'])
        self.assertIn('/T', ejecutar.call_args.args[0])

    def test_watchdog_no_cierra_perfil_con_otro_trabajador_activo(self):
        with bucle.Control(9265).worker(), mock.patch.dict(sys.modules, {'meta_web': mock.Mock()}):
            bucle.matar_arbol(Proceso(0), 9265, ejecutar=mock.Mock())
            sys.modules['meta_web'].matar_perfil.assert_not_called()

    def test_pausa_global_no_se_confunde_con_proceso_colgado(self):
        with tempfile.TemporaryDirectory() as tmp:
            clock = [0]
            process, kill = Proceso(8), mock.Mock()
            def sleep(seconds):
                clock[0] += 3000
            with mock.patch.object(bucle.Control, 'remaining', return_value=7200):
                self.assertEqual(bucle.tanda(1, 9265, popen=mock.Mock(return_value=process), dormir=sleep,
                                            reloj=lambda: clock[0], mtime=lambda: 0, matar=kill,
                                            registro=Path(tmp) / 'log'), 0)
            kill.assert_not_called()


if __name__ == '__main__':
    unittest.main()
