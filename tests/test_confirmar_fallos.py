"""Caso 12 de la revisión GPT (25/11): un fallo suelto se marcaba `FALLA: tests/...` y la carga paraba sin reintento.

Solo es FALLA (determinista) lo que falla dos veces seguidas sobre la misma revisión; lo demás sale INESTABLE.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import confirmar_fallos as cf  # noqa: E402


def determinista(salida):
    """La misma expresión que lee publish-radar-refresh.py para no reintentar."""
    texto = (ROOT / 'scripts/publish-radar-refresh.py').read_text(encoding='utf-8')
    patron = re.search(r"DETERMINISTA = re\.compile\(r'(.+?)', re\.M\)", texto).group(1)
    return [linea[linea.index('tests/'):] for linea in re.findall(patron, salida, re.M)]  # como firmas_deterministas


class ConfirmarFallosTest(unittest.TestCase):
    @staticmethod
    def correr(modo, ficheros, rcs):
        llamadas, salida = [], []

        def ejecutar(cmd):
            llamadas.append(cmd)
            return rcs[cmd[-1].replace('\\', '/').split('/')[-1]], 'traza'
        fallan, inestables = cf.confirmar(modo, ficheros, ejecutar, salida.append)
        return fallan, inestables, '\n'.join(salida), llamadas

    def test_el_plazo_vencido_mata_tambien_a_los_nietos(self):
        """R3-10 GPT: un contrato colgado no deja vivo a lo que lanzó (servidor, navegador) para los siguientes."""
        import os
        import subprocess
        import tempfile
        import time
        from unittest.mock import patch

        def vivo(pid):
            if os.name == 'nt':
                fuera = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, check=False).stdout
                return str(pid) in fuera
            try:
                os.kill(pid, 0)
            except OSError:
                return False
            return True

        with tempfile.TemporaryDirectory() as tmp:
            pidfile = Path(tmp) / 'nieto.pid'
            nieto = f'import os,time; open({str(pidfile)!r},"w").write(str(os.getpid())); time.sleep(60)'
            hijo = f'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",{nieto!r}]); time.sleep(60)'
            with patch.object(cf, 'TIEMPO_S', 3):
                rc, salida = cf.ejecutar([sys.executable, '-c', hijo])
            self.assertEqual(rc, 124, salida)
            pid = int(pidfile.read_text())
            for _ in range(20):
                if not vivo(pid):
                    break
                time.sleep(0.25)
            self.assertFalse(vivo(pid), 'el nieto sobrevivió al plazo vencido')

    def test_un_fallo_que_no_se_repite_no_es_determinista(self):
        fallan, inestables, salida, _ = self.correr('script', ['tests/test-red.py', 'tests/test-roto.py'],
                                                    {'test-red.py': 0, 'test-roto.py': 1})
        self.assertEqual((fallan, inestables), (['tests/test-roto.py'], ['tests/test-red.py']))
        self.assertEqual(determinista(salida), ['tests/test-roto.py'])
        self.assertIn('INESTABLE: tests/test-red.py', salida)

    def test_modos_y_rc5(self):
        # rc 5 («NO TESTS RAN») ya no vale: también lo da un setUpClass roto (CPython #136442). El envoltorio
        # run-unittest-contract.py devuelve 0 para los contratos que comprueban al importarse.
        fallan, inestables, _, llamadas = self.correr('unittest', ['tests/test_x.py', 'tests/test_x.py', ''],
                                                      {'test_x.py': 5})
        self.assertEqual((fallan, inestables), (['tests/test_x.py'], []), 'rc 5 falla y no se repite dos veces')
        self.assertEqual(llamadas[0][1:], ['scripts/run-unittest-contract.py', 'tests/test_x.py'])
        self.assertEqual(cf.orden('node', 'tests/a.mjs'), ['node', 'tests/a.mjs'])
        self.assertEqual(self.correr('script', ['tests/test-y.py'], {'test-y.py': 5})[0], ['tests/test-y.py'])

    def test_flaky_bloquea_solo_en_pr_de_codigo(self):
        """CI-028: en una PR de código un fallo que pasa al repetir es rojo; en la carga, main o manual, aviso."""
        self.assertTrue(cf.flaky_bloquea({'GITHUB_EVENT_NAME': 'pull_request', 'GITHUB_HEAD_REF': 'fix/x'}))
        self.assertTrue(cf.flaky_bloquea({'GITHUB_EVENT_NAME': 'merge_group'}))
        self.assertFalse(cf.flaky_bloquea({'GITHUB_EVENT_NAME': 'pull_request',
                                           'GITHUB_HEAD_REF': 'automation/reading-catalogue-2026-12-07'}))
        for evento in ('push', 'schedule', 'workflow_dispatch', 'workflow_run', ''):
            self.assertFalse(cf.flaky_bloquea({'GITHUB_EVENT_NAME': evento}), evento)
        self.assertTrue(cf.flaky_bloquea({'FLAKY_BLOQUEA': '1'}))
        self.assertFalse(cf.flaky_bloquea({'FLAKY_BLOQUEA': '0', 'GITHUB_EVENT_NAME': 'pull_request'}))

    def test_lista_permitida_con_caducidad(self):
        import datetime
        import json
        import tempfile
        hoy = datetime.date(2026, 12, 7)
        entradas = [
            {'test': 'tests/test-a.py', 'motivo': 'carrera de puertos', 'issue': '#1', 'caduca': '2026-12-31'},
            {'test': 'tests/test-b.py', 'motivo': 'vieja', 'issue': '#2', 'caduca': '2026-12-01'},
            {'test': 'tests/test-c.py', 'motivo': 'sin issue', 'issue': '', 'caduca': '2027-01-01'},
            {'test': 'tests/test-d.py', 'motivo': 'fecha rota', 'issue': '#4', 'caduca': 'pronto'},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'p.json'
            ruta.write_text(json.dumps(entradas), encoding='utf-8')
            permitidos = cf.leer_permitidos(ruta)
            ruta.write_text('{roto', encoding='utf-8')
            self.assertEqual(cf.leer_permitidos(ruta), [], 'ilegible no permite nada')
        self.assertEqual([e['test'] for e in permitidos], ['tests/test-a.py', 'tests/test-b.py', 'tests/test-d.py'])
        inestables = ['tests/test-a.py', 'tests/test-b.py', 'tests/test-c.py', 'tests/test-d.py', 'tests/test-e.py']
        ok, rojo = cf.clasificar(inestables, permitidos, hoy, True)
        self.assertEqual(ok, ['tests/test-a.py'])
        self.assertEqual(rojo, inestables[1:], 'caducada, incompleta, fecha rota o ausente: rojo')
        self.assertEqual(cf.clasificar(inestables, permitidos, hoy, False), (inestables, []))
        self.assertEqual(cf.clasificar(inestables, permitidos, datetime.date(2026, 12, 31), True)[0], ['tests/test-a.py'])

    def test_main_pr_flaky_rojo_sin_falla_determinista(self):
        """El flaky de una PR sale rojo pero sin `FALLA:` (la carga lo leería como determinista y no reintentaría)."""
        import contextlib
        import io
        import os
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            lista, resumen = Path(tmp) / 'failed', Path(tmp) / 'summary.md'
            lista.write_text('tests/test-a.py\n', encoding='utf-8')
            (Path(tmp) / 'test-a.py.log').write_text('AssertionError: carrera\n', encoding='utf-8')
            fuera = io.StringIO()
            entorno = {'GITHUB_EVENT_NAME': 'pull_request', 'GITHUB_HEAD_REF': 'fix/x', 'GITHUB_SHA': 'abcdef1234567',
                       'GITHUB_STEP_SUMMARY': str(resumen)}
            with patch.dict(os.environ, entorno), patch.object(cf, 'ejecutar', lambda cmd: (0, 'ok')), \
                    patch.object(cf, 'leer_permitidos', lambda: []), contextlib.redirect_stdout(fuera):
                rc = cf.main(['--modo', 'script', '--logs', tmp, str(lista)])
            self.assertEqual(rc, 1)
            self.assertIn('FLAKY: tests/test-a.py', fuera.getvalue())
            self.assertEqual(determinista(fuera.getvalue()), [])
            texto = resumen.read_text(encoding='utf-8')
            self.assertIn('| FLAKY bloqueante | `tests/test-a.py` |', texto)
            self.assertIn('AssertionError: carrera', texto)
            self.assertIn('abcdef123456', texto)
            with patch.dict(os.environ, {**entorno, 'GITHUB_HEAD_REF': 'automation/reading-catalogue-x'}), \
                    patch.object(cf, 'ejecutar', lambda cmd: (0, 'ok')), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cf.main(['--modo', 'script', str(lista)]), 0, 'la carga sigue sin bloquearse')

    def test_timeout_separado_de_falla(self):
        timeouts = []
        fallan, _ = cf.confirmar('script', ['tests/test-t.py', 'tests/test-f.py'],
                                 lambda cmd: (124 if cmd[-1].endswith('test-t.py') else 1, ''), lambda *_: None,
                                 timeouts=timeouts)
        self.assertEqual((fallan, timeouts), (['tests/test-t.py', 'tests/test-f.py'], ['tests/test-t.py']))
        texto = cf.resumen('script', fallan, timeouts, [], [], entorno={})
        self.assertIn('| TIMEOUT | `tests/test-t.py` |', texto)
        self.assertIn('| FALLA | `tests/test-f.py` |', texto)
        self.assertEqual(cf.resumen('script', [], [], [], [], entorno={}), '')

    def test_lista_permitida_del_repo_es_valida(self):
        import json
        datos = json.loads((ROOT / 'tests/flaky-permitidos.json').read_text(encoding='utf-8'))
        self.assertIsInstance(datos, list)
        self.assertEqual(cf.leer_permitidos(), datos, 'toda entrada lleva test, motivo, issue y caduca')
        for e in datos:
            self.assertTrue((ROOT / e['test']).exists(), f'entrada muerta: {e["test"]}')

    def test_sin_lista_sale_bien(self):
        self.assertEqual(cf.main(['--modo', 'node', str(ROOT / 'no-existe.txt')]), 0)

    def test_la_puerta_no_marca_falla_sin_repetir(self):
        """Ningún paso de la puerta ni el runner compartido (que también usa main-contratos.yml) imprime `FALLA:`
        por su cuenta: todos pasan por confirmar_fallos."""
        gate = '\n'.join((ROOT / r).read_text(encoding='utf-8') for r in (
            '.github/workflows/required-merge-gate.yml', 'scripts/run-python-contracts.sh', 'scripts/run-node-contracts.sh'))
        self.assertNotIn("sed 's/^/FALLA: /'", gate)
        self.assertNotIn('echo "FALLA: ', gate)
        for trozo in ('for tipo in script unittest', 'failed-$tipo', 'confirmar_fallos.py --modo "$tipo"', 'confirmar_fallos.py --modo node'):
            self.assertIn(trozo, gate)


if __name__ == '__main__':
    unittest.main()
