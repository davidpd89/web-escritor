"""Despliegue pendiente (26/12): lo fusionado en main se despacha a Deploy Pages sin esperar a un cron que se pierde.

Medido en 7 días: mediana de 50 min, p90 de 100 min y máximo de 5 h de fusión a despliegue (527 commits). Contrato:
se despacha si main va por delante de lo desplegado, una sola vez por punta (nada si ya hay un despliegue de esa punta
en vuelo), nunca por cambios que no se publican ni en bucle tras un fallo; el workflow corre en cada push a main y
cada 10 min, sin concurrencia que cancele, y Deploy Pages conserva su candado (`build` sin cancelar el que corre).
"""
import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import despliegue_pendiente as d  # noqa: E402

A, B, C = 'a' * 40, 'b' * 40, 'c' * 40


class Decidir(unittest.TestCase):
    def test_ya_desplegado(self):
        self.assertFalse(d.decidir(A, A, [], [])[0])

    def test_main_por_delante_se_despacha(self):
        seguir, motivo = d.decidir(B, A, [{'headSha': A, 'status': 'completed', 'conclusion': 'success'}],
                                   ['index.html'])
        self.assertTrue(seguir, motivo)

    def test_punta_en_vuelo_no_despacha_otro(self):
        for estado in ('queued', 'in_progress', 'pending', 'waiting'):
            self.assertFalse(d.decidir(B, A, [{'headSha': B, 'status': estado}], ['index.html'])[0], estado)

    def test_despliegue_de_una_punta_vieja_en_vuelo_si_despacha(self):
        # Fusiones durante un despliegue: el nuevo despacho queda pendiente y sustituye al pendiente anterior.
        self.assertTrue(d.decidir(C, A, [{'headSha': B, 'status': 'in_progress'}], ['data/x.json'])[0])

    def test_solo_cambios_que_no_se_publican(self):
        rutas = ['.ci/informe.md', 'tests/test_x.py', 'docs/a.md', '.github/workflows/otro.yml', 'AGENTS.md']
        self.assertFalse(d.decidir(B, A, [], rutas)[0])
        self.assertTrue(d.decidir(B, A, [], rutas + ['.github/workflows/deploy-pages.yml'])[0])
        self.assertTrue(d.decidir(B, A, [], ['scripts/build-public-dist.py'])[0])

    def test_sin_rutas_o_sin_despliegue_previo_se_despliega(self):
        self.assertTrue(d.decidir(B, A, [], None)[0])
        self.assertTrue(d.decidir(B, None, [], None)[0])

    def test_tras_un_fallo_de_la_misma_punta_no_hay_bucle(self):
        runs = [{'headSha': B, 'status': 'completed', 'conclusion': 'failure'}]
        self.assertFalse(d.decidir(B, A, runs, ['index.html'])[0])
        # Cancelado (sustituido en el grupo) sí se vuelve a despachar.
        self.assertTrue(d.decidir(B, A, [{'headSha': B, 'status': 'completed', 'conclusion': 'cancelled'}],
                                  ['index.html'])[0])


class Despachar(unittest.TestCase):
    def test_despacha_con_before_sha_y_espera_a_verlo(self):
        llamadas, vistas = [], {'n': 0}

        def gh(*args):
            llamadas.append(args)
            if args[:2] == ('run', 'list'):
                if '-s' in args:
                    return f'[{{"headSha": "{A}"}}]'
                vistas['n'] += 1
                return f'[{{"headSha": "{B}", "status": "queued"}}]' if vistas['n'] > 1 else '[]'
            return ''

        with mock.patch.object(d, 'rutas_entre', return_value=['index.html']), mock.patch.object(d.time, 'sleep'):
            self.assertEqual(d.despachar('o/r', B, gh=gh), 0)
        disparo = [a for a in llamadas if a[:2] == ('workflow', 'run')]
        self.assertEqual(len(disparo), 1)
        self.assertIn(f'before_sha={A}', disparo[0])
        self.assertIn('main', disparo[0])


class Medida(unittest.TestCase):
    def test_latencia_hasta_el_primer_despliegue_que_lo_contiene(self):
        t0 = dt.datetime(2026, 12, 25, 10, tzinfo=dt.timezone.utc)
        m = lambda n: t0 + dt.timedelta(minutes=n)  # noqa: E731
        commits = [{'sha': A, 'fecha': m(0), 'publica': True}, {'sha': B, 'fecha': m(10), 'publica': False},
                   {'sha': C, 'fecha': m(20), 'publica': True}]
        # El despliegue de A acaba a los 30; el de C, a los 80. B no publica y no cuenta.
        r = d.latencias(commits, [{'headSha': A, 'fin': m(30)}, {'headSha': C, 'fin': m(80)}], m(100))
        self.assertEqual(r['commits_que_publican'], 2)
        self.assertEqual(r['max_min'], 60)
        self.assertEqual(r['mediana_min'], 30)
        r = d.latencias(commits, [{'headSha': A, 'fin': m(30)}], m(100))
        self.assertEqual(r['sin_desplegar'], [{'sha': C[:9], 'min': 80}])


class Workflow(unittest.TestCase):
    def setUp(self):
        self.wf = yaml.safe_load((ROOT / '.github/workflows/despliegue-pendiente.yml').read_text(encoding='utf-8'))
        self.deploy = yaml.safe_load((ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8'))

    def test_disparos_push_a_main_y_red_cada_10_min(self):
        on = self.wf.get('on', self.wf.get(True))
        self.assertEqual(on['push'], {'branches': ['main']})
        crons = [c['cron'] for c in on['schedule']]
        self.assertEqual(len(crons), 1)
        minutos = [int(x) for x in crons[0].split()[0].split(',')]
        self.assertEqual(len(minutos), 6)
        self.assertFalse({0, 30} & set(minutos), 'GitHub pierde los schedules de :00 y :30')

    def test_un_despachador_a_la_vez_sin_cancelar(self):
        self.assertEqual(self.wf['concurrency'], {'group': 'despliegue-pendiente', 'cancel-in-progress': False})
        job = self.wf['jobs']['despachar']
        self.assertEqual(job['permissions'].get('actions'), 'write')
        self.assertIn('despliegue_pendiente.py despachar', job['steps'][-1]['run'])

    def test_deploy_pages_nunca_dos_a_la_vez(self):
        self.assertEqual(self.deploy['jobs']['build']['concurrency'],
                         {'group': 'pages-build', 'cancel-in-progress': False})
        on = self.deploy.get('on', self.deploy.get(True))
        self.assertNotIn('push', on)
        self.assertIn('before_sha', on['workflow_dispatch']['inputs'])


if __name__ == '__main__':
    unittest.main()
