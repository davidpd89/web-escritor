"""scripts/ci_tiempos.py con datos de ejemplo, sin red (17/12/2026)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import ci_tiempos as ct  # noqa: E402

GATE = '.github/workflows/required-merge-gate.yml'
PA11Y = '.github/workflows/pa11y-baseline.yml'
MAIN = 'Contratos en main tras fusionar'


def d(h, m=0, dia=17):
    return f'2026-12-{dia:02d}T{h:02d}:{m:02d}:00Z'


def run(rid, sha, ruta, creado, conclusion='success', intento=1, evento='pull_request', rama='x', workflow=None,
        inicio=None, fin=None):
    return {'id': rid, 'workflow': workflow or ruta.split('/')[-1], 'ruta': ruta, 'evento': evento, 'sha': sha,
            'rama': rama, 'estado': 'completed', 'conclusion': conclusion, 'creado': creado,
            'inicio': inicio or creado, 'fin': fin or creado, 'intento': intento, 'prs': []}


def job(jid, nombre, creado, inicio, fin, conclusion='success'):
    return {'id': jid, 'nombre': nombre, 'estado': 'completed', 'conclusion': conclusion, 'creado': creado,
            'inicio': inicio, 'fin': fin, 'intento': 1, 'etiquetas': []}


def datos_ejemplo():
    commits = [
        {'sha': 'A' * 40, 'fecha': d(8, 5), 'mensaje': 'primer cambio', 'padres': ['x']},
        {'sha': 'B' * 40, 'fecha': d(9, 0), 'mensaje': "Merge branch 'main' into feat", 'padres': ['p', 'q']},
        {'sha': 'C' * 40, 'fecha': d(10, 0), 'mensaje': 'arreglo', 'padres': ['B' * 40]},
    ]
    pr1 = {'numero': 1, 'titulo': 'PR de ejemplo', 'rama': 'feat', 'autor': 'yo', 'bot': False, 'creada': d(8, 0),
           'fusionada': d(11, 30), 'head_sha': 'C' * 40, 'ficheros': 2, 'adiciones': 10, 'borrados': 5,
           'commits': commits, 'eventos': [{'evento': 'ready_for_review', 'fecha': d(8, 30)}]}
    # PR 2: un solo push, la puerta se relanzó (attempt 2) y los jobs nacieron 40 min después
    pr2 = {'numero': 2, 'titulo': 'PR con rerun', 'rama': 'otra', 'autor': 'yo', 'bot': False, 'creada': d(9, 0, 16),
           'fusionada': d(12, 0), 'head_sha': 'D' * 40, 'ficheros': 1, 'adiciones': 1, 'borrados': 0,
           'commits': [{'sha': 'D' * 40, 'fecha': d(10, 0), 'mensaje': 'x', 'padres': ['z']}], 'eventos': []}
    runs = [
        # main estuvo rojo de 08:00 a 08:50
        run(900, 'm1', '.github/workflows/main-contratos.yml', d(8, 0), 'failure', evento='push', rama='main',
            workflow=MAIN),
        run(901, 'm2', '.github/workflows/main-contratos.yml', d(8, 50), 'success', evento='push', rama='main',
            workflow=MAIN),
        run(101, 'A' * 40, GATE, d(8, 30), 'failure'),           # el run del ready, dentro del main rojo
        run(102, 'B' * 40, GATE, d(9, 0), 'cancelled'),          # sustituido por el push de las 10:00
        run(103, 'C' * 40, GATE, d(10, 0)),
        run(104, 'C' * 40, PA11Y, d(10, 0)),
        run(201, 'D' * 40, GATE, d(10, 0), intento=2, inicio=d(10, 40)),
    ]
    jobs = {
        '103': [job(1, 'plan / plan', d(10, 0), d(10, 20), d(10, 21)),
                job(2, 'matriz', d(10, 21), d(10, 35), d(10, 50)),
                job(3, 'Required merge gate', d(10, 50), d(11, 5), d(11, 6))],
        '104': [job(4, f'shard {i}', d(10, 0), d(10, 2), d(10, 10)) for i in range(4)],
        '201': [job(5, 'Required merge gate', d(10, 40), d(10, 42), d(10, 52))],
    }
    return {'generado': d(13, 0), 'repo': 'x/y', 'dias': 1, 'desde': d(0, 0), 'requeridos': ['Required merge gate'],
            'prs': [pr1, pr2], 'runs': runs, 'jobs': jobs}


class Utilidades(unittest.TestCase):
    def test_merge_de_main(self):
        self.assertTrue(ct.es_merge_de_main({'padres': ['a', 'b']}))
        self.assertTrue(ct.es_merge_de_main({'mensaje': "Merge branch 'main' into x", 'padres': ['a']}))
        self.assertFalse(ct.es_merge_de_main({'mensaje': 'arreglo', 'padres': ['a']}))

    def test_percentiles(self):
        self.assertEqual(ct.mediana([1, 3, 2]), 2)
        self.assertEqual(ct.percentil([1, 2, 3, 4, 5], 90), 4.6)
        self.assertIsNone(ct.mediana([]))

    def test_tramos_de_main_rojo(self):
        tramos = ct.intervalos_main_rojo(datos_ejemplo()['runs'])
        self.assertEqual(len(tramos), 1)
        self.assertEqual(tramos[0][2], 900)
        self.assertEqual(tramos[0][1], ct.t(d(8, 50)))


class Analisis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = ct.analizar(datos_ejemplo())
        cls.p1 = next(p for p in cls.a['prs'] if p['numero'] == 1)
        cls.p2 = next(p for p in cls.a['prs'] if p['numero'] == 2)

    def test_ultimo_push_a_fusion(self):
        self.assertEqual(self.p1['ultimo_push_a_fusion_min'], 90.0)

    def test_desglose_del_ultimo_push_suma_el_total(self):
        s = self.p1['segmentos']
        self.assertEqual(s['espera_runner_nivel1'], 20.0)
        self.assertEqual(s['espera_runner_niveles_serie'], 29.0)  # 14 + 15
        self.assertEqual(s['ejecucion_jobs'], 17.0)
        self.assertEqual(s['cola_fusion'], 24.0)
        propios = sum(v for k, v in s.items() if not k.startswith('reintento_'))
        self.assertAlmostEqual(propios, 90.0, delta=0.2)

    def test_reintentos_clasificados(self):
        s = self.p1['segmentos']
        self.assertEqual(s['reintento_main_rojo'], 30.0)            # 08:30 → 09:00, falló con main rojo
        self.assertEqual(s['reintento_cancelado_por_push'], 60.0)   # 09:00 → 10:00, sustituido
        causas = {x['causa'] for x in self.p1['pushes_abandonados']}
        self.assertEqual(causas, {'reintento_main_rojo', 'reintento_cancelado_por_push'})
        self.assertEqual(self.p1['ejemplos_run']['reintento_main_rojo'], 101)

    def test_camino_critico_y_niveles(self):
        c = self.p1['camino_critico']
        self.assertEqual(c['check'], 'Required merge gate')
        self.assertEqual(c['niveles'], 3)
        self.assertEqual(c['cadena'], ['plan / plan', 'matriz', 'Required merge gate'])
        self.assertEqual(c['run'], 103)

    def test_workflows_y_jobs_por_push(self):
        self.assertEqual(self.p1['workflows_ultimo_push'], 2)
        self.assertEqual(self.p1['jobs_ultimo_push'], 7)
        self.assertEqual(self.p1['pushes'], 3)
        ultimo = self.p1['por_push'][-1]
        self.assertTrue(ultimo['jobs_exacto'])
        self.assertFalse(self.p1['por_push'][0]['jobs_exacto'])

    def test_rerun(self):
        self.assertEqual(self.p2['segmentos']['rerun'], 40.0)
        self.assertEqual(self.p2['reruns'], 1)
        self.assertEqual(self.p2['ejemplos_run']['rerun'], 201)

    def test_causas_ordenadas_con_ejemplos(self):
        minutos = [c['minutos_total'] for c in self.a['causas']]
        self.assertEqual(minutos, sorted(minutos, reverse=True))
        espera = next(c for c in self.a['causas'] if c['causa'] == 'espera_runner_niveles_serie')
        self.assertEqual(espera['ejemplos'][0]['pr'], 1)
        self.assertEqual(espera['ejemplos'][0]['run'], 103)
        self.assertEqual(espera['minutos_por_dia'], 29.0)  # dias = 1

    def test_resumen_y_pequenas(self):
        r = self.a['resumen']
        self.assertEqual(r['prs'], 2)
        self.assertEqual(r['prs_pequenas'], 2)
        self.assertEqual(r['ultimo_push_a_fusion_min']['mediana'], 105.0)  # PR1 90 y PR2 120

    def test_espera_por_job_y_carga_de_main(self):
        por = {e['job']: e for e in self.a['espera_por_job']}
        self.assertEqual(por['plan / plan']['mediana'], 20.0)
        self.assertEqual(por['Required merge gate']['veces'], 2)  # PR1 (15 min) y PR2 (2 min)
        self.assertEqual(por['Required merge gate']['minutos_total'], 17.0)
        self.assertEqual(self.a['resumen']['workflows_por_push_a_main']['pushes'], 2)
        self.assertEqual(self.a['resumen']['runs_pr_saltados_por_plan']['required-merge-gate.yml'], {'runs': 2, 'saltados': 0})
        self.assertEqual(self.a['resumen']['prs_con_borrador'], 1)  # PR1 pasó por ready_for_review

    def test_camino_critico_agregado(self):
        self.assertEqual(self.a['camino_critico'][0]['check'], 'Required merge gate')
        self.assertEqual(self.a['camino_critico'][0]['veces'], 2)


def datos_rerun():
    """Run relanzado: el job `plan` conserva sus horas de entonces (creado > iniciado) y la matriz se repitió 2 h después."""
    pr = {'numero': 3, 'titulo': 'PR relanzada', 'rama': 'r', 'autor': 'yo', 'bot': False, 'creada': d(9, 50),
          'fusionada': d(12, 30), 'head_sha': 'E' * 40, 'ficheros': 1, 'adiciones': 1, 'borrados': 0, 'eventos': [],
          'commits': [{'sha': 'E' * 40, 'fecha': d(10, 0), 'mensaje': 'x', 'padres': ['z']}]}
    runs = [run(301, 'E' * 40, GATE, d(10, 0), intento=2, inicio=d(12, 0))]
    jobs = {'301': [job(11, 'plan / plan', d(12, 0), d(10, 0), d(10, 1)),
                    job(12, 'matriz', d(12, 0), d(12, 5), d(12, 20)),
                    job(13, 'Required merge gate', d(12, 20), d(12, 21), d(12, 22))]}
    return {'generado': d(13, 0), 'repo': 'x/y', 'dias': 1, 'desde': d(0, 0), 'requeridos': ['Required merge gate'],
            'prs': [pr], 'runs': runs, 'jobs': jobs}


def datos_update_branch(gate_verde: bool):
    commits = [{'sha': 'F' * 40, 'fecha': d(8, 0), 'mensaje': 'a', 'padres': ['z']},
               {'sha': 'G' * 40, 'fecha': d(9, 0), 'mensaje': "Merge branch 'main' into r", 'padres': ['F' * 40, 'm']}]
    pr = {'numero': 4, 'titulo': 'update-branch', 'rama': 'r', 'autor': 'yo', 'bot': False, 'creada': d(8, 0),
          'fusionada': d(10, 0), 'head_sha': 'G' * 40, 'ficheros': 1, 'adiciones': 1, 'borrados': 0, 'eventos': [],
          'commits': commits}
    runs = [run(401, 'F' * 40, GATE, d(8, 0), 'success' if gate_verde else 'cancelled'),
            run(402, 'G' * 40, GATE, d(9, 0))]
    jobs = {'402': [job(21, 'Required merge gate', d(9, 0), d(9, 5), d(9, 30))]}
    return {'generado': d(13, 0), 'repo': 'x/y', 'dias': 1, 'desde': d(0, 0), 'requeridos': ['Required merge gate'],
            'prs': [pr], 'runs': runs, 'jobs': jobs}


class RunsRelanzadosYUpdateBranch(unittest.TestCase):
    def test_hueco_de_relanzamiento_es_rerun_y_no_hay_esperas_negativas(self):
        p = ct.analizar(datos_rerun())['prs'][0]
        s = p['segmentos']
        self.assertEqual(s['rerun'], 119.0)             # de las 10:01 (fin de plan) a las 12:00 (matriz relanzada)
        self.assertEqual(s['espera_runner_niveles_serie'], 6.0)  # matriz 5 + resumen 1
        self.assertEqual(s['ejecucion_jobs'], 17.0)
        self.assertEqual(s['cola_fusion'], 8.0)
        self.assertNotIn('hueco_entre_niveles', s)
        self.assertTrue(all(e['espera_min'] >= 0 for e in p['esperas_nivel']))
        self.assertLess(abs(s.get('residuo', 0)), 1)

    def test_update_branch_con_la_puerta_verde_o_sin_terminar(self):
        verde = ct.analizar(datos_update_branch(True))['prs'][0]
        self.assertEqual(verde['segmentos']['reintento_update_branch_gate_verde'], 60.0)
        sin = ct.analizar(datos_update_branch(False))['prs'][0]
        self.assertEqual(sin['segmentos']['reintento_update_branch'], 60.0)


class Salida(unittest.TestCase):
    def test_markdown_y_json(self):
        a = ct.analizar(datos_ejemplo())
        md = ct.markdown(a)
        self.assertIn('Top 10 causas', md)
        self.assertIn('Required merge gate', md)
        json.dumps(a)  # serializable

    def test_cli_desde_datos(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'datos.json'
            f.write_text(json.dumps(datos_ejemplo()), encoding='utf-8')
            salida = Path(tmp) / 'a.json'
            self.assertEqual(ct.main(['--desde-datos', str(f), '--json', str(salida)]), 0)
            self.assertEqual(json.loads(salida.read_text(encoding='utf-8'))['resumen']['prs'], 2)

    def test_cli_rechaza_ruta_fuera_del_repo(self):
        with self.assertRaises(SystemExit):
            ct.main(['--desde-datos', '../../fuera.json'])
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'datos.json'
            f.write_text(json.dumps(datos_ejemplo()), encoding='utf-8')
            for flag in ('--json', '--md', '--md-inventario'):
                with self.assertRaises(SystemExit):
                    ct.main(['--desde-datos', str(f), flag, '../../fuera.out'])
        with self.assertRaises(SystemExit):
            ct._ruta_segura(str(Path(Path.home().anchor) / 'fuera-del-repo' / 'x.json'))

    def test_inventario(self):
        with tempfile.TemporaryDirectory() as tmp:
            wf = Path(tmp) / '.github' / 'workflows'
            wf.mkdir(parents=True)
            (wf / 'required-merge-gate.yml').write_text(
                'name: Gate\non:\n  pull_request:\n  push:\n    branches: [main]\njobs:\n  plan:\n    name: plan / plan\n'
                '    runs-on: ubuntu-latest\n  final:\n    name: Required merge gate\n    needs: plan\n', encoding='utf-8')
            (wf / 'pa11y-baseline.yml').write_text(
                'name: Pa11y\non:\n  pull_request:\n    paths: ["a/**"]\njobs:\n  x:\n    runs-on: ubuntu-latest\n',
                encoding='utf-8')
            datos = datos_ejemplo()
            inv = {w['archivo'].split('/')[-1]: w for w in ct.inventario(datos, {}, Path(tmp))}
            gate, pa = inv['required-merge-gate.yml'], inv['pa11y-baseline.yml']
            self.assertTrue(gate['obligatorio'])
            self.assertIn('duplicado_pr_y_main', gate['marcas'])
            self.assertFalse(pa['obligatorio'])
            self.assertIn('pr_no_obligatorio_con_paths', pa['marcas'])
            self.assertIn('plan / plan', gate['jobs_yaml']['plan']['name'])
            tabla = ct.markdown_inventario(list(inv.values()))
            self.assertIn('| required-merge-gate.yml | pull_request, push[main] |', tabla)
            self.assertIn('pull_request[paths]', tabla)
            self.assertEqual(gate['jobs_cortos_90s'], ['plan / plan'])  # el resumen dura 1 y 10 min: mediana 5,5 min


class Recoleccion(unittest.TestCase):
    def test_recolectar_con_api_falsa(self):
        ahora = datetime(2026, 12, 17, 13, 0, tzinfo=timezone.utc)
        pedidas = []

        def api(ruta):
            pedidas.append(ruta)
            if '/pulls?state=closed' in ruta:
                return [{'number': 7, 'merged_at': d(11, 30), 'updated_at': d(11, 30), 'base': {'ref': 'main'}},
                        {'number': 8, 'merged_at': None, 'updated_at': d(11, 0), 'base': {'ref': 'main'}}]
            if ruta.endswith('/pulls/7'):
                return {'title': 't', 'head': {'ref': 'r', 'sha': 'S' * 40}, 'user': {'login': 'u', 'type': 'User'},
                        'created_at': d(9), 'merged_at': d(11, 30), 'changed_files': 1, 'additions': 2, 'deletions': 3}
            if '/pulls/7/commits' in ruta:
                return [{'sha': 'S' * 40, 'commit': {'committer': {'date': d(10)}, 'message': 'm\ncuerpo'},
                         'parents': [{'sha': 'P'}]}]
            if '/issues/7/timeline' in ruta:
                return [{'event': 'ready_for_review', 'created_at': d(9, 30)}, {'event': 'commented'}]
            if '/actions/runs?created=' in ruta:
                return {'workflow_runs': [{'id': 5, 'name': 'Gate', 'path': GATE, 'event': 'pull_request',
                                           'head_sha': 'S' * 40, 'head_branch': 'r', 'status': 'completed',
                                           'conclusion': 'success', 'created_at': d(10), 'run_started_at': d(10),
                                           'updated_at': d(10, 30), 'run_attempt': 1, 'pull_requests': [{'number': 7}]}]}
            if '/actions/runs/5/jobs' in ruta:
                return {'jobs': [{'id': 1, 'name': 'Required merge gate', 'status': 'completed',
                                  'conclusion': 'success', 'created_at': d(10), 'started_at': d(10, 5),
                                  'completed_at': d(10, 30)}]}
            if '/rules/branches/main' in ruta:
                return [{'type': 'required_status_checks',
                         'parameters': {'required_status_checks': [{'context': 'Required merge gate'}]}}]
            raise AssertionError(f'ruta inesperada: {ruta}')

        datos = ct.recolectar(7, api=api, ahora=ahora, avisar=lambda m: None)
        self.assertEqual([p['numero'] for p in datos['prs']], [7])
        self.assertEqual(datos['prs'][0]['commits'][0]['mensaje'], 'm')
        self.assertEqual([e['evento'] for e in datos['prs'][0]['eventos']], ['ready_for_review'])
        self.assertEqual(datos['requeridos'], ['Required merge gate'])
        self.assertEqual(list(datos['jobs']), ['5'])
        a = ct.analizar(datos)
        self.assertEqual(a['prs'][0]['camino_critico']['check'], 'Required merge gate')
        self.assertEqual(a['prs'][0]['segmentos']['espera_runner_nivel1'], 5.0)


if __name__ == '__main__':
    unittest.main()
