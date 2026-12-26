"""La puerta nunca queda saltada (= aprobada) y sus comprobaciones previas fallan antes de los contratos."""
import importlib.util
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
JOBS = yaml.safe_load((ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8'))['jobs']
TRABAJOS = ['contratos-1', 'contratos-2', 'contratos-3', 'comprobaciones', 'evidencia-2', 'evidencia-3', 'public-artifact-contract']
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

    def test_no_queda_congelacion_de_main(self):
        """Desde el corte (ADR 0002) ninguna PR espera a la carga: la PR de datos ya no lleva HTML generado."""
        self.assertNotIn('espera', JOBS)
        self.assertFalse((ROOT / 'scripts/congelar_main.py').exists())
        for wf in (ROOT / '.github/workflows').glob('*.yml'):
            self.assertNotIn('congelar_main', wf.read_text(encoding='utf-8'), wf.name)

    def test_la_puerta_no_puede_quedar_saltada(self):
        # 17/12: previa, orden y construir son un solo job de nivel 1 (un nivel menos de cola de runners).
        self.assertNotIn('if', JOBS['construir'])
        self.assertNotIn('needs', JOBS['construir'])
        puerta = JOBS['required-merge-gate']
        self.assertEqual(puerta['needs'], ['construir', *TRABAJOS, 'catalogo-humo'])
        # El humo del catálogo sí lleva if (solo corre si la PR toca el catálogo): la puerta exige su resultado
        # según el modo de la previa, y saltado solo vale con modo none (ADR 0003).
        self.assertIn('catalogue_mode', JOBS['catalogo-humo']['if'])
        # #1939: los generados se construyen una vez (job construir) y los jobs que los usan esperan a ese job.
        # always() y no !cancelled(): con una dependencia cancelada el agregador quedaba saltado y GitHub da por
        # aprobado un check obligatorio saltado; los pasos test rechazan cancelled y skipped.
        self.assertEqual(puerta['if'], '${{ always() }}')
        # Todo corre tras la previa, y la puerta exige cada resultado: saltados o cancelados = roja.
        # Jobs sueltos, sin matriz: GitHub puede agregar como success una matriz con una entrada cancelada.
        # El orden de los contratos (10/12) lo sube `construir`: los tres trozos reparten con la misma lista.
        for job in TRABAJOS:
            # 26/12: el artefacto (el check obligatorio) exige además los contratos de lo tocado, que corren a la vez.
            espera = ['construir', 'contratos-tocados'] if job == 'public-artifact-contract' else 'construir'
            self.assertEqual(JOBS[job]['needs'], espera, job)
            if job != 'public-artifact-contract':
                # 23/12 (David): en la PR solo construir + artefacto; lo pesado corre de noche y a mano.
                self.assertEqual(JOBS[job]['if'], "${{ github.event_name != 'pull_request' }}", job)
            else:
                self.assertEqual(JOBS[job]['if'], '${{ always() }}')
            self.assertNotIn('strategy', JOBS[job])
        exige = [s for s in puerta['steps'] if s.get('env') == {
            'CONTRATOS_1': '${{ needs.contratos-1.result }}', 'CONTRATOS_2': '${{ needs.contratos-2.result }}',
            'CONTRATOS_3': '${{ needs.contratos-3.result }}',
            'COMPROBACIONES': '${{ needs.comprobaciones.result }}',
            'EVIDENCIA_2': '${{ needs.evidencia-2.result }}', 'EVIDENCIA_3': '${{ needs.evidencia-3.result }}',
            'ARTEFACTO': '${{ needs.public-artifact-contract.result }}', 'EVENTO': '${{ github.event_name }}'}]
        self.assertEqual(len(exige), 1)
        run = exige[0]['run']
        self.assertTrue(run.strip().startswith('test "$ARTEFACTO" = success'))
        self.assertIn('test "$CONTRATOS_1" = success && test "$CONTRATOS_2" = success && test "$CONTRATOS_3" = success && test "$COMPROBACIONES" = success && test "$EVIDENCIA_2" = success && test "$EVIDENCIA_3" = success', run)
        self.assertTrue(all('if' not in s for s in exige))

    def test_los_trozos_de_contratos_cubren_todos(self):
        """Los contratos van partidos en jobs sueltos (05/12): sus trozos N/M deben ser exactamente 1/M..M/M, sin
        huecos, y ningún job corre guion o subrayado entero aparte (repetiría la mitad de la batería)."""
        trozos = []
        for nombre, job in JOBS.items():
            for paso in job.get('steps', []):
                orden = paso.get('run', '').split()
                self.assertNotIn(orden[2:3], (['guion'], ['subrayado']), nombre)
                if orden[:3] == ['bash', 'scripts/run-python-contracts.sh', 'todos']:
                    trozos.append(orden[3] if len(orden) > 3 else '1/1')
        total = {t.split('/')[1] for t in trozos}
        self.assertEqual(len(total), 1, trozos)
        m = int(total.pop())
        self.assertEqual(sorted(trozos), sorted(f'{n}/{m}' for n in range(1, m + 1)))
        self.assertEqual(len(trozos), sum(1 for j in TRABAJOS if j.startswith('contratos-')))

    def test_la_puerta_solo_agrega_y_las_comprobaciones_van_en_paralelo(self):
        """Con la batería dentro de la puerta, duraba contratos + resto (51 + 25 min), no el más lento."""
        puerta = JOBS['required-merge-gate']
        self.assertEqual([s['run'].split()[0] for s in puerta['steps']], ['test', 'test', 'test'])
        self.assertLessEqual(puerta['timeout-minutes'], 10)
        nombres = [s.get('name') for s in JOBS['comprobaciones']['steps']]
        self.assertIn('Reject CI-skip markers', nombres)
        # El artefacto público se construye una sola vez, en su propio job de la puerta (#1872).
        self.assertNotIn('Build final public artifact', nombres)
        self.assertIn('Build final public artifact', [s.get('name') for s in JOBS['public-artifact-contract']['steps']])

    def test_el_obligatorio_no_se_salta_si_falla_la_construccion(self):
        """GitHub aprueba un check obligatorio saltado (25/12, #3136): tiene que correr siempre y empezar exigiéndola."""
        job = JOBS['public-artifact-contract']
        self.assertEqual(job['if'], '${{ always() }}')
        primero = job['steps'][0]
        self.assertEqual(primero['env'], {'CONSTRUIR': '${{ needs.construir.result }}'})
        self.assertEqual(primero['run'], 'test "$CONSTRUIR" = success')

    def test_si_la_previa_no_acaba_bien_la_puerta_cae(self):
        pasos = [s for s in JOBS['required-merge-gate']['steps'] if 'run' in s]
        self.assertEqual(pasos[0]['env'], {'CONSTRUIR': '${{ needs.construir.result }}'})
        self.assertNotIn('if', pasos[0])
        self.assertEqual(pasos[0]['run'].strip(), 'test "$CONSTRUIR" = success')

    def test_sonar_va_en_la_evidencia_3_sin_job_propio(self):
        """17/12: SonarCloud era un job de 6 s de p50 en un nivel aparte; va al final de la evidencia 3/3."""
        self.assertNotIn('sonar', JOBS)
        pasos = JOBS['evidencia-3']['steps']
        sonar = [i for i, s in enumerate(pasos) if 'sonar_puerta.py' in s.get('run', '')]
        self.assertEqual(len(sonar), 1)
        self.assertEqual(sonar[0], len(pasos) - 1, 'el último: cuando llega, SonarCloud suele haber terminado')
        self.assertEqual(JOBS['evidencia-3']['permissions'].get('checks'), 'read')

    def test_gate_local_conoce_todas_las_expresiones(self):
        local = _modulo('gate_local', 'scripts/gate-local.py')
        # Las claves salen de local_values(): una expresión nueva del gate exige darle valor local, no tocar este test.
        valores = local.local_values()
        for paso in local.steps():
            for texto in [paso['run'], *map(str, (paso.get('env') or {}).values())]:
                local.expand(texto, valores)
        self.assertEqual(valores['needs.construir.result'], 'success')

    def test_gate_local_da_a_cada_paso_su_propio_log(self):
        """Los trozos se llaman igual en el workflow: en local cada una escribe su log (Codex, #1801)."""
        local = _modulo('gate_local', 'scripts/gate-local.py')
        nombres = [p['name'] for p in local.steps()]
        self.assertEqual(len(nombres), len(set(nombres)))
        self.assertEqual(sum(1 for p in local.steps() if p.get('paralelo')), 3)

    def test_cada_job_de_contratos_construye_pagefind_antes(self):
        """Pagefind ya no va en git (#1778): la mitad 2 del guion nació sin construirlo y cayó (04/12, #1801)."""
        for job in (j for j in TRABAJOS if j.startswith('contratos-')):
            pasos = JOBS[job]['steps']
            materializar = [i for i, s in enumerate(pasos) if s.get('uses') == './.github/actions/materializar'
                            and (s.get('with') or {}).get('pagefind') == 'true']
            contratos = [i for i, s in enumerate(pasos) if 'run-python-contracts.sh' in s.get('run', '')]
            self.assertTrue(materializar and contratos and materializar[0] < contratos[0], job)


if __name__ == '__main__':
    unittest.main()
