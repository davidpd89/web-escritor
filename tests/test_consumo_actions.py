import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import consumo_actions as ca  # noqa: E402


def run(i, nombre, evento, creado, inicio, fin, conclusion='success', status='completed'):
    return {'id': i, 'name': nombre, 'event': evento, 'created_at': creado, 'run_started_at': inicio,
            'updated_at': fin, 'conclusion': conclusion, 'status': status}


class ReservaDeCupo(unittest.TestCase):
    def setUp(self):
        self.addCleanup(ca._cupo_bajo.clear)
        ca._cupo_bajo.clear()

    def respuesta(self, quedan, codigo=0):
        texto = f'HTTP/2.0 200 OK\r\nX-Ratelimit-Remaining: {quedan}\r\n\r\n' + '{"jobs": [{"name": "a"}], "total_count": 1}'
        return mock.patch.object(ca.subprocess, 'run', return_value=mock.Mock(returncode=codigo, stdout=texto, stderr=''))

    def test_stops_asking_when_only_the_reserve_is_left(self):
        with self.respuesta(ca.RESERVA) as run_:
            self.assertEqual([j['name'] for j in ca.jobs_de(1)], ['a'])
            self.assertFalse(ca._cupo_bajo.is_set())
        with self.respuesta(ca.RESERVA - 1):
            self.assertEqual([j['name'] for j in ca.jobs_de(2)], ['a'])
        with self.respuesta(ca.RESERVA) as run_:
            self.assertIsNone(ca.jobs_de(3))
            run_.assert_not_called()

    def test_a_rejected_call_counts_as_missing_and_stops_the_rest(self):
        with self.respuesta(0, codigo=1):
            self.assertIsNone(ca.jobs_de(1))
        self.assertTrue(ca._cupo_bajo.is_set())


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

    def test_metodo_counts_red_prs_retries_and_red_main_time(self):
        def r(i, nombre, rama, fin, conclusion, evento='pull_request', intento=1):
            d = run(i, nombre, evento, fin, fin, fin, conclusion)
            d.update(head_branch=rama, run_attempt=intento)
            return d
        runs = [
            r(1, ca.PUERTA, 'a', '2026-12-02T10:00:00Z', 'failure'),
            r(2, ca.PUERTA, 'a', '2026-12-02T11:00:00Z', 'success', intento=2),
            r(3, ca.PUERTA, 'b', '2026-12-02T10:00:00Z', 'success'),
            r(4, ca.CONTRATOS_MAIN, 'main', '2026-12-02T10:00:00Z', 'failure', 'push'),
            r(5, ca.CONTRATOS_MAIN, 'main', '2026-12-02T10:30:00Z', 'failure', 'push'),
            r(6, ca.CONTRATOS_MAIN, 'main', '2026-12-02T12:00:00Z', 'success', 'push'),
            r(7, ca.CONTRATOS_MAIN, 'main', '2026-12-02T13:00:00Z', 'failure', 'push'),
        ]
        m = ca.metodo(runs, ahora=dt.datetime(2026, 12, 2, 14, tzinfo=dt.timezone.utc))
        self.assertEqual((m['ramas_pr'], m['ramas_rojas'], m['relanzados']), (2, 1, 1))
        self.assertEqual(round(m['main_rojo_min']), 120 + 60)
        self.assertTrue(m['main_rojo_ahora'])
        self.assertIn('1/2 (50 %)', ca.markdown_metodo(m))

    def test_fantasmas_sin_jobs_no_cuentan_como_fallos_ni_ramas_rojas(self):
        def r(i, rama, conclusion):
            d = run(i, ca.PUERTA, 'pull_request', '2026-12-10T10:00:00Z', '2026-12-10T10:00:00Z',
                    '2026-12-10T12:00:00Z', conclusion)
            d['head_branch'] = rama
            return d
        runs = [r(1, 'radar', 'failure'), r(2, 'radar', 'success'), r(3, 'otra', 'failure')]
        detalle = {1: [], 2: [{'name': 'x'}], 3: [{'name': 'x'}]}  # el 1 se marcó rojo sin ejecutar nada
        fantasmas = ca.fantasmas_de(runs, detalle)
        self.assertEqual(fantasmas, {1})
        self.assertEqual(ca.fantasmas_de(runs, {}), set())  # sin detalle no se adivina
        fila = ca.resumir(runs, {2: 5.0, 3: 5.0}, fantasmas)[0]
        self.assertEqual((fila['runs'], fila['fallidos'], fila['fantasmas'], round(fila['reloj'])), (2, 1, 1, 240))
        m = ca.metodo(runs, fantasmas=fantasmas)
        self.assertEqual((m['ramas_pr'], m['ramas_rojas']), (2, 1))
        self.assertIn('fantasmas (fallidos sin jobs, no cuentan): 1', ca.markdown([fila], 7, True))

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



class RunsSinFiltros(unittest.TestCase):
    """02/12: más de 1.000 runs en un día. El tope de la API solo existe con filtros (created, branch...): se pagina
    el listado sin filtros, de más reciente a más antiguo, y se corta al pasar `desde`."""

    def api_falsa(self, total, inicio=dt.datetime(2026, 12, 3, 23, 59, tzinfo=dt.timezone.utc), paso_min=1):
        pedidas = []

        def api(ruta):
            pedidas.append(ruta)
            pagina = int(ruta.split('&page=')[1].split('&')[0])
            ids = range((pagina - 1) * 100, min(pagina * 100, total))
            return {'workflow_runs': [{'id': i, 'created_at': (inicio - dt.timedelta(minutes=i * paso_min))
                                       .strftime('%Y-%m-%dT%H:%M:%SZ')} for i in ids]}
        return api, pedidas

    def test_mas_de_mil_runs_en_un_dia_no_se_truncan(self):
        api, pedidas = self.api_falsa(5000, paso_min=0.5)  # 2.880 runs en 24 h
        runs = ca.runs_desde(dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc), api=api)
        self.assertEqual(len(runs), 2879)
        self.assertTrue(all('created=' not in r and 'branch=' not in r for r in pedidas))
        self.assertEqual(len(pedidas), 29)  # corta en la página que ya llega a antes de `desde`

    def test_corta_en_desde_y_acepta_una_fecha(self):
        api, pedidas = self.api_falsa(10_000, paso_min=60)
        runs = ca.runs_desde(dt.date(2026, 12, 3), api=api)
        self.assertEqual([r['id'] for r in runs], list(range(24)))
        self.assertEqual(len(pedidas), 1)

    def test_repetidos_por_desplazamiento_se_quitan(self):
        def api(ruta):
            pagina = int(ruta.split('&page=')[1].split('&')[0])
            base = (pagina - 1) * 100 - (pagina - 1)  # cada página repite el último de la anterior
            return {'workflow_runs': [{'id': i, 'created_at': '2026-12-03T10:00:00Z'} for i in range(base, base + 100)]
                    if pagina < 3 else []}
        runs = ca.runs_desde(dt.date(2026, 12, 3), api=api)
        self.assertEqual(len(runs), len({r['id'] for r in runs}))

    def test_sin_fin_avisa_en_vez_de_cortar_en_silencio(self):
        api = lambda ruta: {'workflow_runs': [{'id': ruta, 'created_at': '2026-12-03T10:00:00Z'}] * 100}  # noqa: E731
        with self.assertRaises(ca.gh_listas.Truncada):
            ca.runs_desde(dt.date(2026, 12, 3), api=api, max_paginas=3)


class Medidas(unittest.TestCase):
    """Mediana/p90 de cola y duración por workflow y job, y rojos con la misma firma (24/12)."""

    def job(self, nombre, creado, inicio, fin, conclusion='success', paso=None):
        steps = [{'name': 'Checkout', 'conclusion': 'success'}]
        if paso:
            steps.append({'name': paso, 'conclusion': 'failure'})
        return {'name': nombre, 'created_at': creado, 'started_at': inicio, 'completed_at': fin,
                'conclusion': conclusion, 'steps': steps}

    def test_percentil_interpola_y_vacio_es_cero(self):
        self.assertEqual(ca.percentil([], 90), 0.0)
        self.assertEqual(ca.percentil([1, 2, 3, 4], 50), 2.5)
        self.assertAlmostEqual(ca.percentil(list(range(11)), 90), 9.0)

    def test_medidas_por_workflow_y_job(self):
        runs = [{'id': 1, 'name': 'Gate'}, {'id': 2, 'name': 'Gate'}]
        jobs = {1: [self.job('tests', '2026-12-24T10:00:00Z', '2026-12-24T10:02:00Z', '2026-12-24T10:12:00Z')],
                2: [self.job('tests', '2026-12-24T11:00:00Z', '2026-12-24T11:06:00Z', '2026-12-24T11:26:00Z',
                             'failure', 'pytest')]}
        f, = ca.medidas_job(runs, jobs)
        self.assertEqual((f['workflow'], f['job'], f['jobs'], round(f['minutos'])), ('Gate', 'tests', 2, 30))
        self.assertEqual((f['cola_p50'], f['dur_p50']), (4.0, 15.0))
        self.assertEqual(f['conclusiones'], {'success': 1, 'failure': 1})

    def test_firma_roja_solo_si_se_repite_mismo_paso(self):
        runs = [{'id': i, 'name': 'Gate'} for i in (1, 2, 3)]
        t = ('2026-12-24T10:00:00Z',) * 3
        jobs = {1: [self.job('tests', *t, 'failure', 'pytest')], 2: [self.job('tests', *t, 'failure', 'pytest')],
                3: [self.job('tests', *t, 'failure', 'lint')]}
        self.assertEqual(ca.firmas_rojas(runs, jobs), {('Gate', 'tests', 'pytest'): [1, 2]})
        self.assertIn('2× Gate / tests / «pytest»', ca.markdown_medidas(ca.medidas_job(runs, jobs),
                                                                       ca.firmas_rojas(runs, jobs)))


class Cancelados(unittest.TestCase):
    """Cada run cancelado se cruza con el siguiente de su workflow y rama para saber quién lo canceló (24/12)."""

    @staticmethod
    def hacer(i, rama, sha, creado, concl='success', evento='pull_request', msg='commit', committer='bot',
            actor='davidpd89', nombre='Required merge gate'):
        return {'id': i, 'name': nombre, 'event': evento, 'head_branch': rama, 'head_sha': sha,
                'created_at': f'2026-12-23T{creado}:00Z', 'conclusion': concl, 'status': 'completed',
                'run_started_at': f'2026-12-23T{creado}:00Z', 'updated_at': f'2026-12-23T{creado}:30Z',
                'head_commit': {'message': msg, 'committer': {'name': committer}},
                'triggering_actor': {'login': actor}}

    def test_causas_por_run_siguiente(self):
        r = self.hacer
        runs = [
            r(1, 'a', 's1', '10:00', 'cancelled'), r(2, 'a', 's2', '10:05'),  # push del worker
            r(3, 'b', 's1', '10:00', 'cancelled'),
            r(4, 'b', 's2', '10:05', msg="Merge branch 'main' into b", committer='GitHub',
              actor=ca.CONTROLADOR),
            r(5, 'c', 's1', '10:00', 'cancelled'),
            r(6, 'c', 's2', '10:05', msg="Merge branch 'main' into c", committer='GitHub'),
            r(7, 'd', 's1', '10:00', 'cancelled'), r(8, 'd', 's2', '10:05', msg='Merge origin/main en d'),
            r(9, 'e', 's1', '10:00', 'cancelled'), r(10, 'e', 's1', '10:05'),
            r(11, 'f', 's1', '10:00', 'cancelled'),
            r(12, 'main', 'm1', '10:00', 'cancelled', 'push', nombre='Check content indexes'),
            r(13, 'main', 'm2', '10:05', evento='push', nombre='Check content indexes'),
        ]
        sig = ca._siguientes(runs)
        causas = {x['id']: ca.causa_cancelado(x, sig[x['id']]) for x in runs if x['conclusion'] == 'cancelled'}
        self.assertEqual(causas, {
            1: 'push nuevo en la rama',
            3: 'update-branch del controlador de fusión',
            5: 'update-branch por la API (davidpd89)',
            7: 'merge de main en local, empujado',
            9: 'mismo commit: otro disparo (reopened/ready/relanzado)',
            11: 'sin run posterior (a mano, API o PR cerrada)',
            12: 'main: push nuevo (fusión seguida)',
        })

    def test_tabla_suma_minutos_de_job_por_causa(self):
        r = self.hacer
        runs = [r(1, 'a', 's1', '10:00', 'cancelled'), r(2, 'a', 's2', '10:05'),
                r(3, 'a', 's3', '10:10', 'cancelled'), r(4, 'a', 's4', '10:15')]
        filas = ca.cancelados(runs, {1: 7.0, 3: 5.0})
        self.assertEqual(filas, [{'workflow': 'Required merge gate', 'evento': 'pull_request',
                                  'causa': 'push nuevo en la rama', 'runs': 2, 'minutos': 12.0}])
        self.assertIn('| push nuevo en la rama | 2 | 12 |', ca.markdown_cancelados(filas, True))
        # sin jobs: minutos de reloj del run (30 s cada uno)
        self.assertEqual(ca.cancelados(runs)[0]['minutos'], 1.0)


if __name__ == '__main__':
    unittest.main()
