"""scripts/puerta_jobs.py: p50 de duración y espera de runner por job de la puerta, sin red (17/12)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import puerta_jobs as pj  # noqa: E402


def job(nombre, creado, inicio, fin, conclusion='success'):
    return {'name': nombre, 'created_at': creado, 'started_at': inicio, 'completed_at': fin, 'conclusion': conclusion}


class PuertaJobs(unittest.TestCase):
    def test_niveles_por_needs_con_nombre_del_job(self):
        jobs = {'a': {'name': 'A'}, 'b': {'needs': 'a'}, 'c': {'name': 'C', 'needs': ['a', 'b']}}
        self.assertEqual(pj.niveles(jobs), {'A': 1, 'b': 2, 'C': 3})

    def test_resumen_duracion_espera_saltados_y_corto(self):
        runs = [
            [job('A', '2026-12-17T10:00:00Z', '2026-12-17T10:02:00Z', '2026-12-17T10:02:30Z'),
             job('B', '2026-12-17T10:03:00Z', '2026-12-17T10:13:00Z', '2026-12-17T10:23:00Z'),
             job('H', '2026-12-17T10:03:00Z', None, None, 'skipped')],
            # Arrastrado de un run relanzado: arrancó antes de «crearse»; cuenta la duración, no la espera.
            [job('A', '2026-12-17T12:00:00Z', '2026-12-17T11:00:00Z', '2026-12-17T11:00:40Z'),
             job('B', '2026-12-17T12:01:00Z', '2026-12-17T12:05:00Z', '2026-12-17T12:15:00Z')],
        ]
        filas = {f['job']: f for f in pj.resumen(runs, {'A': 1, 'B': 2, 'H': 2})}
        self.assertEqual(filas['A']['duracion_p50_s'], 35)
        self.assertEqual(filas['A']['espera_p50_min'], 2.0)
        self.assertTrue(filas['A']['corto'])
        self.assertEqual(filas['B']['duracion_p50_s'], 600)
        self.assertEqual(filas['B']['espera_p50_min'], 7.0)
        self.assertFalse(filas['B']['corto'])
        self.assertEqual((filas['H']['corridos'], filas['H']['saltados'], filas['H']['corto']), (0, 1, False))
        self.assertEqual([f['job'] for f in pj.resumen(runs, {'A': 1, 'B': 2, 'H': 2})], ['A', 'B', 'H'])


if __name__ == '__main__':
    unittest.main()
