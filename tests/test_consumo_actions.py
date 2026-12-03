import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import consumo_actions as ca  # noqa: E402


def run(i, nombre, evento, creado, inicio, fin, conclusion='success', status='completed'):
    return {'id': i, 'name': nombre, 'event': evento, 'created_at': creado, 'run_started_at': inicio,
            'updated_at': fin, 'conclusion': conclusion, 'status': status}


class Resumir(unittest.TestCase):
    def test_groups_by_workflow_and_event_with_queue_and_wall_minutes(self):
        runs = [
            run(1, 'Reflow', 'pull_request', '2026-12-02T10:00:00Z', '2026-12-02T10:30:00Z', '2026-12-02T11:30:00Z'),
            run(2, 'Reflow', 'pull_request', '2026-12-02T10:00:00Z', '2026-12-02T10:10:00Z', '2026-12-02T10:40:00Z',
                conclusion='cancelled'),
            run(3, 'Reflow', 'push', '2026-12-02T10:00:00Z', '2026-12-02T10:00:00Z', '2026-12-02T10:05:00Z'),
            run(4, 'Gate', 'pull_request', '2026-12-02T10:00:00Z', None, None, status='queued'),
        ]
        filas = {(f['workflow'], f['evento']): f for f in ca.resumir(runs, {1: 120.0, 2: 30.0, 3: 5.0})}
        pr = filas[('Reflow', 'pull_request')]
        self.assertEqual((pr['runs'], round(pr['reloj']), pr['cancelados'], pr['jobs']), (2, 90, 1, 150.0))
        self.assertEqual(pr['cola_media'], 20.0)
        self.assertNotIn(('Gate', 'pull_request'), filas)  # en cola: aún no consume
        self.assertEqual(ca.resumir(runs, {1: 120.0, 2: 30.0, 3: 5.0})[0]['workflow'], 'Reflow')

    def test_bad_or_missing_timestamps_count_zero(self):
        self.assertEqual(ca.minutos(None, '2026-12-02T10:00:00Z'), 0.0)
        self.assertEqual(ca.minutos('2026-12-02T11:00:00Z', '2026-12-02T10:00:00Z'), 0.0)

    def test_markdown_has_totals(self):
        filas = ca.resumir([run(1, 'A', 'push', '2026-12-02T10:00:00Z', '2026-12-02T10:00:00Z',
                                '2026-12-02T10:10:00Z')])
        self.assertIn('Runs: 1 · minutos de reloj: 10', ca.markdown(filas, 7, False))


class PorJob(unittest.TestCase):
    def test_job_rows_sum_runner_minutes_and_real_queue(self):
        j = lambda n, c, i, f: {'name': n, 'created_at': c, 'started_at': i, 'completed_at': f}  # noqa: E731
        detalle = {1: [j('Espera a la carga', '2026-12-02T10:00:00Z', '2026-12-02T10:20:00Z', '2026-12-02T12:20:00Z')],
                   2: [j('Espera a la carga', '2026-12-02T10:00:00Z', '2026-12-02T10:00:00Z', '2026-12-02T10:01:00Z'),
                       j('lint', '2026-12-02T10:00:00Z', '2026-12-02T10:02:00Z', '2026-12-02T10:05:00Z')]}
        filas = ca.por_job(detalle)
        self.assertEqual(filas[0]['job'], 'Espera a la carga')
        self.assertEqual((filas[0]['jobs'], round(filas[0]['minutos']), filas[0]['cola_media']), (2, 121, 10.0))

    def test_skipped_jobs_do_not_count(self):
        api = lambda ruta: {'jobs': [{'name': 'a', 'conclusion': 'skipped'}, {'name': 'b', 'conclusion': 'success'}]}  # noqa: E731
        self.assertEqual([x['name'] for x in ca.jobs_de(1, api)], ['b'])



class RunsPorDia(unittest.TestCase):
    def test_one_query_per_day_and_no_duplicates(self):
        pedidas = []

        def api(ruta):
            pedidas.append(ruta)
            return {'workflow_runs': [{'id': 7}, {'id': len(pedidas) * 100}]}
        runs = ca.runs_desde(dt.datetime(2026, 11, 30, 15, tzinfo=dt.timezone.utc), api=api, hoy=dt.date(2026, 12, 2))
        self.assertEqual([r.split('created=')[1].split('&')[0] for r in pedidas], 
                         [f'{d}T00:00:00Z..{d}T23:59:59Z' for d in ('2026-11-30', '2026-12-01', '2026-12-02')])
        self.assertEqual(sorted(r['id'] for r in runs), [7, 100, 200, 300])

    def test_a_day_over_the_search_cap_is_split_in_halves(self):
        # 02/12: más de 1.000 runs en un día; el día entero salía Truncada y no había medida.
        pedidas = []

        def api(ruta):
            rango = ruta.split('created=')[1].split('&')[0]
            pagina = int(ruta.split('page=')[1].split('&')[0]) if 'page=' in ruta else 1
            pedidas.append(rango)
            if rango.startswith('2026-12-02T00:00:00Z..2026-12-02T23'):  # el día entero: siempre página llena
                return {'workflow_runs': [{'id': pagina * 1000 + i} for i in range(100)]}
            return {'workflow_runs': [{'id': hash(rango) % 10_000_000}]}
        runs = ca.runs_desde(dt.date(2026, 12, 2), api=api, hoy=dt.date(2026, 12, 2))
        self.assertEqual(len(runs), 2)
        self.assertIn('2026-12-02T00:00:00Z..2026-12-02T11:59:59Z', pedidas)
        self.assertIn('2026-12-02T12:00:00Z..2026-12-02T23:59:59Z', pedidas)


if __name__ == '__main__':
    unittest.main()
