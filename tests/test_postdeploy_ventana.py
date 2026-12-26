"""«Post-deploy deep audit» no puede volver a quedarse días sin ningún run completado (24/12).

Medido: desde #2754 (23/12) solo la disparan un cron y workflow_dispatch; del 09/12 al 23/12 ningún cron de este
workflow terminó en success (llegaban con 7-20 h de retraso y el grupo de concurrencia los cancelaba). El arreglo:
dos cron separados, el job «ventana» que deja el segundo en segundos si hoy ya hubo auditoría completa, y un
grupo de concurrencia que no cancela el que va. Este test vigila las tres cosas y la lógica de la ventana.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows' / 'postdeploy-deep-audit.yml'
SPEC = importlib.util.spec_from_file_location('postdeploy_ventana', ROOT / 'scripts' / 'postdeploy_ventana.py')
ventana = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ventana)


def _job(texto, nombre):
    m = re.search(r'^  ' + re.escape(nombre) + r':\n(.*?)(?=^  [\w-]+:\n|\Z)', texto, re.S | re.M)
    if not m:
        raise AssertionError(f'falta el job {nombre}')
    return m.group(1)


class WorkflowRespaldo(unittest.TestCase):
    def setUp(self):
        self.wf = WF.read_text(encoding='utf-8')

    def test_dos_cron_separados_al_menos_6_horas(self):
        horas = sorted(int(h) for h in re.findall(r"cron: '\d+ (\d+) \* \* \*'", self.wf))
        self.assertGreaterEqual(len(horas), 2, 'hace falta un cron de respaldo diario')
        self.assertGreaterEqual(horas[-1] - horas[0], 6, 'el respaldo debe caer lejos del nocturno')

    def test_dispatch_sigue_disponible(self):
        self.assertIn('workflow_dispatch:', self.wf)

    def test_concurrencia_no_cancela_el_que_va_fuera_de_pr(self):
        m = re.search(r"^concurrency:\n(?:.*\n)*?  cancel-in-progress: (.+)$", self.wf, re.M)
        self.assertIsNotNone(m)
        valor = m.group(1).strip()
        self.assertNotEqual(valor, 'true')
        self.assertEqual(valor, "${{ github.event_name == 'pull_request' }}")

    def test_jobs_caros_esperan_a_la_ventana(self):
        for nombre in ('production-parity', 'production-focus-contract'):
            bloque = _job(self.wf, nombre)
            self.assertIn('needs: ventana', bloque, nombre)
            self.assertIn("needs.ventana.outputs.correr == 'true'", bloque, nombre)

    def test_ventana_ligera_y_con_permiso_de_leer_actions(self):
        bloque = _job(self.wf, 'ventana')
        self.assertIn('actions: read', bloque)
        self.assertIn('scripts/postdeploy_ventana.py', bloque)
        self.assertRegex(bloque, r'timeout-minutes: [1-9]\b')
        self.assertNotIn('needs:', bloque)


class LogicaVentana(unittest.TestCase):
    HOY = '2026-12-24'

    def _run(self, i, dia, conclusion):
        return {'id': i, 'created_at': f'{dia}T03:50:00Z', 'jobs': [{'name': 'production-parity', 'conclusion': conclusion}]}

    def test_dispatch_siempre(self):
        self.assertTrue(ventana.decidir('workflow_dispatch', [self._run(1, self.HOY, 'success')], self.HOY)[0])

    def test_cron_sin_runs_hoy_audita(self):
        self.assertTrue(ventana.decidir('schedule', [self._run(1, '2026-12-23', 'success')], self.HOY)[0])

    def test_cron_tras_auditoria_completa_hoy_se_salta(self):
        for conclusion in ('success', 'failure'):
            self.assertFalse(ventana.decidir('schedule', [self._run(1, self.HOY, conclusion)], self.HOY)[0], conclusion)

    def test_skipped_y_cancelled_no_cuentan(self):
        runs = [self._run(1, self.HOY, 'skipped'), self._run(2, self.HOY, 'cancelled'), self._run(3, self.HOY, None)]
        self.assertTrue(ventana.decidir('schedule', runs, self.HOY)[0])

    def test_audita_lo_publicado_y_no_la_punta_de_main(self):
        runs = [{'conclusion': 'success', 'head_sha': 'viejo', 'created_at': '2026-12-26T08:00:00Z'},
                {'conclusion': 'success', 'head_sha': 'publicado', 'created_at': '2026-12-26T10:00:00Z'},
                {'conclusion': None, 'head_sha': 'desplegando', 'created_at': '2026-12-26T10:30:00Z'}]
        self.assertEqual((ventana.publicado(runs), ventana.publicado(runs[2:])), ('publicado', ''))
        yml = (ROOT / '.github/workflows/postdeploy-deep-audit.yml').read_text(encoding='utf-8')
        trabajos = [_job(yml, n) for n in re.findall(r'^  ([\w-]+):\n', yml.split('\njobs:', 1)[1], re.M)]
        usan = [j for j in trabajos if 'needs.ventana.outputs.sha || github.sha' in j]
        self.assertGreaterEqual(len(usan), 5)
        for job in usan:  # sin depender de ella directamente, el dato llega vacío
            self.assertRegex(job, r'needs: (ventana\n|\[ventana, )')

    def test_no_se_cuenta_a_si_mismo(self):
        self.assertTrue(ventana.decidir('schedule', [self._run(7, self.HOY, 'success')], self.HOY, run_actual=7)[0])


if __name__ == '__main__':
    unittest.main()
