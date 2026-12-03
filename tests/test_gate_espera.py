"""La espera a la carga no come el plazo de la puerta y la puerta nunca queda saltada (= aprobada)."""
import importlib.util
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
JOBS = yaml.safe_load((ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8'))['jobs']
TOPE_RUNNER = 360  # minutos: máximo de un job en un runner de GitHub, aunque timeout-minutes declare más


def _modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GateEsperaTests(unittest.TestCase):
    def test_ningun_job_declara_mas_de_lo_que_dura_un_runner(self):
        for nombre, job in JOBS.items():
            self.assertLessEqual(job['timeout-minutes'], TOPE_RUNNER, nombre)

    def test_la_espera_va_aparte_y_no_ocupa_un_runner_durante_la_carga(self):
        # 02/12: las esperas de hasta 330 min llenaban la cola que necesitaba la CI del radar (bloqueo circular).
        self.assertTrue(any('congelar_main.py aparcar' in s.get('run', '') for s in JOBS['espera']['steps']))
        self.assertFalse(any('congelar_main.py' in s.get('run', '') for s in JOBS['required-merge-gate']['steps']))
        self.assertLessEqual(JOBS['espera']['timeout-minutes'], 10)
        self.assertEqual(JOBS['espera']['permissions'].get('pull-requests'), 'write', 'aparca en borrador')

    def test_la_puerta_no_puede_quedar_saltada(self):
        self.assertNotIn('if', JOBS['espera'])
        puerta = JOBS['required-merge-gate']
        self.assertEqual(puerta['needs'], 'espera')
        self.assertEqual(puerta['if'], 'always()')

    def test_si_la_espera_no_acaba_bien_la_puerta_cae_antes_de_probar(self):
        pasos = [s for s in JOBS['required-merge-gate']['steps'] if 'run' in s]
        self.assertEqual(pasos[0]['env'], {'ESPERA': '${{ needs.espera.result }}'})
        self.assertNotIn('if', pasos[0])
        self.assertEqual(pasos[0]['run'].strip(), 'test "$ESPERA" = success')

    def test_gate_local_conoce_todas_las_expresiones(self):
        local = _modulo('gate_local', 'scripts/gate-local.py')
        valores = dict.fromkeys(('head.sha', 'base.sha', 'pull_request.title', 'pull_request.body'), 'x')
        valores['needs.espera.result'] = re.search(r"'needs.espera.result': '(\w+)'",
                                                   (ROOT / 'scripts/gate-local.py').read_text(encoding='utf-8')).group(1)
        for paso in local.steps():
            for texto in [paso['run'], *map(str, (paso.get('env') or {}).values())]:
                local.expand(texto, valores)
        self.assertEqual(valores['needs.espera.result'], 'success')


if __name__ == '__main__':
    unittest.main()
