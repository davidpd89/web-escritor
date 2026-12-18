import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import metricas_pr as m  # noqa: E402

REQ = {'a', 'b'}
PR = {'number': 7, 'title': 't', 'createdAt': '2026-12-01T10:00:00Z', 'mergedAt': '2026-12-01T12:00:00Z'}


def cr(nombre, ini, fin, concl='success', job=11):
    return {'name': nombre, 'started_at': ini, 'completed_at': fin, 'conclusion': concl,
            'details_url': f'https://github.com/x/y/actions/runs/5/job/{job}'}


def jobs(i):
    return {11: {'created_at': '2026-12-01T10:50:00Z'}}.get(i)


class Metricas(unittest.TestCase):
    def test_minutos_desconocido_nunca_cero(self):
        self.assertIsNone(m.minutos(None, '2026-12-01T10:00:00Z'))
        self.assertIsNone(m.minutos('2026-12-01T11:00:00Z', '2026-12-01T10:00:00Z'))
        self.assertEqual(m.minutos('2026-12-01T10:00:00Z', '2026-12-01T10:00:00Z'), 0.0)

    def test_etapas_de_un_pr(self):
        runs = [cr('a', '2026-12-01T11:00:00Z', '2026-12-01T11:10:00Z', job=11),
                cr('b', '2026-12-01T11:00:00Z', '2026-12-01T11:30:00Z', 'skipped', job=12), cr('otro', None, None)]
        r = m.metricas_pr(PR, [{'event': 'ready_for_review', 'created_at': '2026-12-01T10:30:00Z'}], runs, REQ, jobs)
        a, b = r['jobs_obligatorios']
        self.assertEqual((a['espera_runner_min'], a['duracion_min']), (10.0, 10.0))
        self.assertIsNone(b['espera_runner_min'])  # sin job de Actions: desconocido, no 0
        self.assertEqual((r['ultimo_verde_a_fusion_min'], r['listo_a_fusion_min'], r['total_min']), (30.0, 90.0, 120.0))
        self.assertEqual(r['faltan_obligatorios'], [])

    def test_sin_verde_completo_no_inventa_tiempo(self):
        runs = [cr('a', '2026-12-01T11:00:00Z', '2026-12-01T11:10:00Z'), cr('b', '2026-12-01T11:00:00Z', None, None)]
        r = m.metricas_pr(PR, [], runs, REQ, jobs)
        self.assertIsNone(r['ultimo_verde_a_fusion_min'])
        self.assertIsNone(r['listo_a_fusion_min'])

    def test_sin_checks_y_faltan(self):
        self.assertIsNone(m.metricas_pr(PR, [], [], REQ, jobs)['ultimo_verde_a_fusion_min'])
        r = m.metricas_pr(PR, [], [cr('a', '2026-12-01T11:00:00Z', '2026-12-01T11:10:00Z')], REQ, jobs)
        self.assertEqual(r['faltan_obligatorios'], ['b'])
        self.assertIsNone(r['ultimo_verde_a_fusion_min'])

    def test_resumen_diez_lineas_y_desconocido(self):
        filas = [m.metricas_pr(dict(PR, number=i), [], [], REQ, jobs) for i in range(30)]
        txt = m.resumen(filas)
        self.assertLessEqual(len(txt.splitlines()), 10)
        self.assertIn(m.DESCONOCIDO, txt)
        self.assertNotIn('verde→fusión 0', txt)

    def test_timeline_cuenta_borradores_y_listo_ultimo(self):
        t = m.etapas_timeline([{'event': 'ready_for_review', 'created_at': '1'}, {'event': 'convert_to_draft'},
                               {'event': 'ready_for_review', 'created_at': '2'}])
        self.assertEqual((t['listo_para_revisar'], t['veces_a_borrador']), ('2', 1))

    def test_salida_solo_escribe_en_el_directorio_actual(self):
        import os, tempfile
        antes = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                orig = m.recoger
                m.recoger = lambda n: []
                try:
                    m.main(['--salida', '../../fuera/m.json'])
                finally:
                    m.recoger = orig
                self.assertEqual(Path(d, 'm.json').read_text(encoding='utf-8').strip(), '[]')
            finally:
                os.chdir(antes)


if __name__ == '__main__':
    unittest.main()

