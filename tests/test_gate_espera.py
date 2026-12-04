"""La espera a la carga no come el plazo de la puerta y la puerta nunca queda saltada (= aprobada)."""
import importlib.util
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
JOBS = yaml.safe_load((ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8'))['jobs']
TRABAJOS = ['contratos-guion', 'contratos-subrayado', 'comprobaciones']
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

    def test_la_espera_va_aparte_y_le_cabe_su_tope(self):
        congelar = _modulo('congelar_main', 'scripts/congelar_main.py')
        self.assertTrue(any('congelar_main.py' in s.get('run', '') for s in JOBS['espera']['steps']))
        self.assertFalse(any('congelar_main.py' in s.get('run', '') for s in JOBS['required-merge-gate']['steps']))
        self.assertGreater(JOBS['espera']['timeout-minutes'], congelar.TOPE_MIN)

    def test_la_puerta_no_puede_quedar_saltada(self):
        self.assertNotIn('if', JOBS['espera'])
        puerta = JOBS['required-merge-gate']
        self.assertEqual(puerta['needs'], ['espera', *TRABAJOS])
        # always() y no !cancelled(): con una dependencia cancelada el agregador quedaba saltado y GitHub da por
        # aprobado un check obligatorio saltado; los pasos test rechazan cancelled y skipped.
        self.assertEqual(puerta['if'], '${{ always() }}')
        # Todo corre tras la espera, y la puerta exige cada resultado: saltados o cancelados = roja.
        # Jobs sueltos, sin matriz: GitHub puede agregar como success una matriz con una entrada cancelada.
        for job in TRABAJOS:
            self.assertEqual(JOBS[job]['needs'], 'espera')
            self.assertNotIn('strategy', JOBS[job])
        exige = [s for s in puerta['steps'] if s.get('env') == {
            'GUION': '${{ needs.contratos-guion.result }}', 'SUBRAYADO': '${{ needs.contratos-subrayado.result }}',
            'COMPROBACIONES': '${{ needs.comprobaciones.result }}'}]
        self.assertEqual([s['run'].strip() for s in exige],
                         ['test "$GUION" = success && test "$SUBRAYADO" = success && test "$COMPROBACIONES" = success'])
        self.assertTrue(all('if' not in s for s in exige))

    def test_la_puerta_solo_agrega_y_las_comprobaciones_van_en_paralelo(self):
        """Con la batería dentro de la puerta, duraba contratos + resto (51 + 25 min), no el más lento."""
        puerta = JOBS['required-merge-gate']
        self.assertEqual([s['run'].split()[0] for s in puerta['steps']], ['test', 'test'])
        self.assertLessEqual(puerta['timeout-minutes'], 10)
        nombres = [s.get('name') for s in JOBS['comprobaciones']['steps']]
        self.assertIn('Reject CI-skip markers', nombres)
        self.assertIn('Build final public artifact', nombres)

    def test_si_la_espera_no_acaba_bien_la_puerta_cae_antes_de_probar(self):
        pasos = [s for s in JOBS['required-merge-gate']['steps'] if 'run' in s]
        self.assertEqual(pasos[0]['env'], {'ESPERA': '${{ needs.espera.result }}'})
        self.assertNotIn('if', pasos[0])
        self.assertEqual(pasos[0]['run'].strip(), 'test "$ESPERA" = success')

    def test_gate_local_conoce_todas_las_expresiones(self):
        local = _modulo('gate_local', 'scripts/gate-local.py')
        # Las claves salen de local_values(): una expresión nueva del gate exige darle valor local, no tocar este test.
        valores = local.local_values()
        for paso in local.steps():
            for texto in [paso['run'], *map(str, (paso.get('env') or {}).values())]:
                local.expand(texto, valores)
        self.assertEqual(valores['needs.espera.result'], 'success')


if __name__ == '__main__':
    unittest.main()
