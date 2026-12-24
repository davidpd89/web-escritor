"""El reparto de reading-intake-qa cubre cada módulo una vez y ningún trozo se acerca al corte del job."""
import importlib.util
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('reparto', RAIZ / 'scripts' / 'reparto_tests_intake.py')
reparto = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reparto)


class RepartoTest(unittest.TestCase):
    def test_cada_modulo_cae_en_un_solo_trozo(self):
        mods = reparto.modulos()
        p = reparto.pesos(mods)
        trozos = reparto.repartir(p, reparto.numero_trozos(p))
        planos = [m for t in trozos for m in t]
        self.assertEqual(sorted(planos), mods)
        self.assertEqual(len(planos), len(set(planos)))
        self.assertIn('test_reading_intake_reparto', planos)

    def test_ningun_trozo_se_acerca_al_corte_del_job(self):
        flujo = (RAIZ / '.github' / 'workflows' / 'reading-intake-qa.yml').read_text(encoding='utf-8')
        corte_s = int(re.search(r'timeout-minutes:\s*(\d+)', flujo[flujo.index('  offline-tests:'):]).group(1)) * 60
        p = reparto.pesos(reparto.modulos())
        for t in reparto.repartir(p, reparto.numero_trozos(p)):
            # Un solo módulo más pesado que el objetivo va solo; aun así, la mitad del corte como máximo.
            self.assertLess(sum(p[m] for m in t), corte_s / 2, t)

    def test_el_numero_de_trozos_crece_con_la_suite(self):
        p = {f'test_reading_{i}': 100.0 for i in range(60)}
        n = reparto.numero_trozos(p)
        doble = {**p, **{f'test_reading_x{i}': 100.0 for i in range(60)}}
        self.assertGreater(reparto.numero_trozos(doble), n)
        self.assertLessEqual(max(sum(doble[m] for m in t) for t in reparto.repartir(doble, reparto.numero_trozos(doble))),
                             reparto.OBJETIVO_S + 100)

    def test_un_modulo_nuevo_sin_tiempo_pesa_la_mediana(self):
        p = reparto.pesos(['test_reading_que_no_existe_aun', *reparto.modulos()])
        self.assertGreater(p['test_reading_que_no_existe_aun'], 0)

    def test_el_flujo_usa_el_reparto(self):
        flujo = (RAIZ / '.github' / 'workflows' / 'reading-intake-qa.yml').read_text(encoding='utf-8')
        self.assertIn('reparto_tests_intake.py matriz', flujo)
        self.assertIn('reparto_tests_intake.py trozo', flujo)
        self.assertNotIn("discover -s tests -p 'test_reading*.py'", flujo)

    def test_materializa_lo_generado_antes_de_los_tests(self):
        """24/12 (t17): lo generado ya no se versiona; sin materializar, ~20 tests caían con FileNotFoundError."""
        flujo = (RAIZ / '.github' / 'workflows' / 'reading-intake-qa.yml').read_text(encoding='utf-8')
        trabajo = flujo[flujo.index('  offline-tests:'):]
        self.assertIn('uses: ./.github/actions/materializar', trabajo)
        self.assertLess(trabajo.index('uses: ./.github/actions/materializar'),
                        trabajo.index('reparto_tests_intake.py trozo'))


    def test_no_repite_en_pr_lo_que_ya_corre_la_puerta(self):
        """r23 (02/12): la puerta corre todos los tests/test_*.py y test-*.py; esta suite en cada PR/lote era un duplicado."""
        flujo = (RAIZ / '.github' / 'workflows' / 'reading-intake-qa.yml').read_text(encoding='utf-8')
        disparo = flujo.split('\njobs:')[0]
        self.assertNotRegex(disparo, r'(?m)^\s+pull_request:')
        self.assertNotRegex(disparo, r'(?m)^\s+push:')
        contratos = (RAIZ / 'scripts' / 'run-python-contracts.sh').read_text(encoding='utf-8')
        # Los recorre todos (en orden de lentitud, con ordenados()): ninguno queda fuera de la puerta.
        self.assertIn("todos) patron='tests/test[-_]*.py'", contratos)
        self.assertIn('mios=$(ordenados "$patron"', contratos)
        publicador = (RAIZ / 'scripts' / 'publish-reading-refresh.py').read_text(encoding='utf-8')
        self.assertNotIn("'reading-intake-qa.yml'", publicador)


if __name__ == '__main__':
    unittest.main()
