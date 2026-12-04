import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('carga_en_curso', ROOT / 'scripts/carga_en_curso.py')
carga = importlib.util.module_from_spec(spec)
spec.loader.exec_module(carga)


class CargaEnCursoTest(unittest.TestCase):
    def test_libre_si_todo_termino_y_no_hay_pr_de_datos(self):
        self.assertEqual(carga.motivos([{'databaseId': 1, 'status': 'completed', 'createdAt': 'x'}],
                                       [{'number': 9, 'headRefName': 'fix/algo'}]), [])

    def test_ejecucion_sin_terminar_o_pr_de_datos_abierta_cuentan(self):
        r = carga.motivos([{'databaseId': 2, 'status': 'in_progress', 'createdAt': 'x'},
                           {'databaseId': 3, 'status': 'queued', 'createdAt': 'y'}],
                          [{'number': 7, 'headRefName': 'automation/reading-catalogue-2026-11-23-5-r2'}])
        self.assertEqual(len(r), 3)

    def test_la_pr_de_textos_propios_no_es_una_carga(self):
        self.assertEqual(carga.motivos([], [{'number': 5, 'headRefName': 'automation/reading-catalogue-textos-2026-11-18-005202'}]), [])

    def test_el_radar_en_curso_tambien_para_las_fusiones(self):
        # 04/12: la cola fusionó durante la CI del radar, este cayó en StaleMerge y la carga falló por radar caducado.
        r = carga.motivos([{'databaseId': 4, 'status': 'in_progress', 'createdAt': 'x', 'flujo': 'radar-clock-refresh.yml',
                            'displayTitle': carga.ENSAYO}], [])
        self.assertEqual(len(r), 1)
        self.assertIn('radar-clock-refresh.yml', r[0])

    def test_vigila_los_mismos_flujos_que_la_espera_de_la_puerta(self):
        self.assertEqual(carga.FLUJOS, carga.congelar_main.FLUJOS)
        self.assertIn('radar-clock-refresh.yml', carga.FLUJOS)


if __name__ == '__main__':
    unittest.main()
