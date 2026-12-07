"""Congelación de main durante la carga (scripts/congelar_main.py): espera, exenciones y fallos abiertos."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import congelar_main as c  # noqa: E402


def consulta_de(*turnos):
    """Cada llamada de la ronda n devuelve los estados del turno n (repite el último)."""
    estado = {'ronda': 0, 'llamadas': 0}

    def consulta(flujo):
        estado['llamadas'] += 1
        if estado['llamadas'] > 2:  # dos flujos por ronda
            estado['llamadas'] = 1
            estado['ronda'] += 1
        turno = turnos[min(estado['ronda'], len(turnos) - 1)]
        return [{'databaseId': 7, 'status': turno.get(flujo, 'completed'), 'createdAt': 'x', 'event': 'schedule'}]
    return consulta


class Reloj:
    def __init__(self):
        self.t = 0

    def dormir(self, s):
        self.t += s

    def ahora(self):
        return self.t


class CongelarMainTest(unittest.TestCase):
    def esperar(self, consulta, head_ref='fix/algo', etiquetas='', tope_s=1000):
        reloj = Reloj()
        salida = []
        rc = c.esperar(head_ref, etiquetas, consulta, reloj.dormir, reloj.ahora, tope_s, 10, salida.append)
        return rc, reloj.t, '\n'.join(salida)

    def test_libre_pasa_enseguida(self):
        rc, t, salida = self.esperar(consulta_de({}))
        self.assertEqual((rc, t), (0, 0))
        self.assertIn('Main libre', salida)

    def test_espera_a_que_acabe_la_carga_y_luego_pasa(self):
        rc, t, salida = self.esperar(consulta_de({'reading-catalogue-sync.yml': 'in_progress'},
                                                 {'reading-catalogue-sync.yml': 'in_progress'}, {}))
        self.assertEqual(rc, 0)
        self.assertEqual(t, 20, 'duerme dos rondas y la tercera la encuentra libre')
        self.assertIn('Main congelado: reading-catalogue-sync.yml', salida)

    def test_el_refresco_del_radar_tambien_congela(self):
        _, t, salida = self.esperar(consulta_de({'radar-clock-refresh.yml': 'in_progress'}, {}))
        self.assertEqual(t, 10)
        self.assertIn('radar-clock-refresh.yml', salida)

    def test_lo_que_esta_en_cola_no_retiene_el_runner(self):
        """03/12: esperas que ocupaban runners por un radar en cola que necesitaba esos runners para arrancar."""
        for estado in ('queued', 'waiting', 'pending', 'requested'):
            for flujo in c.FLUJOS:
                rc, t, salida = self.esperar(consulta_de({flujo: estado}))
                self.assertEqual((rc, t), (0, 0), (flujo, estado))
                self.assertIn('Main libre', salida)

    def test_el_segador_si_cuenta_la_carga_en_cola(self):
        self.assertTrue(c.activas(consulta_de({'reading-catalogue-sync.yml': 'queued'}), (c.CARGA,)))

    def test_la_pr_de_la_carga_y_las_de_revision_no_esperan(self):
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        for rama in ('automation/reading-catalogue-2026-11-24', 'automation/radar-clock-refresh', 'revision/paquete-06'):
            rc, t, _ = self.esperar(ocupada, head_ref=rama)
            self.assertEqual((rc, t), (0, 0), rama)

    def test_etiqueta_de_emergencia(self):
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        self.assertEqual(self.esperar(ocupada, etiquetas='bug, sin-congelar')[:2], (0, 0))
        self.assertEqual(self.esperar(ocupada, etiquetas='sin-congelar-no')[0], 1)  # no exenta: cae al agotar el tope

    def test_si_no_se_puede_mirar_no_congela(self):
        def roto(flujo):
            raise subprocess.CalledProcessError(1, 'gh')
        rc, t, salida = self.esperar(roto)
        self.assertEqual((rc, t), (0, 10 * (c.ERRORES - 1)), 'reintenta antes de abrir')
        self.assertIn('No se pudo mirar', salida)

    def test_un_fallo_suelto_de_gh_no_abre_main_en_plena_carga(self):
        """Caso 7 de la revisión GPT (25/11): un 502 de gh abría main con la carga en marcha."""
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'}, {'reading-catalogue-sync.yml': 'in_progress'}, {})
        fallos = {'n': 1}

        def a_ratos(flujo):
            if fallos['n']:
                fallos['n'] -= 1
                raise subprocess.CalledProcessError(1, 'gh')
            return ocupada(flujo)
        rc, t, salida = self.esperar(a_ratos)
        self.assertEqual(rc, 0)
        self.assertIn('Main congelado', salida)
        self.assertIn('Main libre', salida)
        self.assertGreaterEqual(t, 20)

    def test_tope_agotado_falla_para_que_lo_relance_el_segador(self):
        rc, t, salida = self.esperar(consulta_de({'reading-catalogue-sync.yml': 'in_progress'}), tope_s=50)
        self.assertEqual((rc, t), (1, 50))
        self.assertIn('lo relanza', salida)

    def test_por_defecto_falla_al_primer_vistazo_sin_ocupar_runner(self):
        reloj, salida = Reloj(), []
        rc = c.esperar('fix/algo', '', consulta_de({'reading-catalogue-sync.yml': 'in_progress'}), reloj.dormir,
                       reloj.ahora, imprimir=salida.append)
        self.assertEqual((rc, reloj.t), (1, 0))

    def test_ejecucion_terminada_no_cuenta(self):
        self.assertEqual(c.activas(consulta_de({'reading-catalogue-sync.yml': 'completed'})), [])


class GhFalso:
    """gh con las PR abiertas en memoria: `pr list` las lista, `pr edit` y `pr ready` las cambian."""

    def __init__(self, prs, rompe=()):
        self.prs = {p['number']: dict(p, labels=[{'name': n} for n in p.get('labels', [])]) for p in prs}
        self.rompe = set(rompe)
        self.llamadas = []
        self.etiquetas = set()

    def __call__(self, *args):
        import json
        self.llamadas.append(args)
        if args[0] == 'api' and args[-3].endswith('/files'):
            numero = int(args[-3].split('/')[-2])
            if numero in self.rompe:
                raise subprocess.CalledProcessError(1, 'gh')
            return '\n'.join(self.prs[numero].get('files', ['data/reading-catalogue.json']))
        if args[:2] == ('pr', 'list'):
            return json.dumps(list(self.prs.values()))
        if args[0] == 'label':
            self.etiquetas.add(args[2])
            return ''
        numero = int(args[2])
        if numero in self.rompe:
            raise subprocess.CalledProcessError(1, 'gh')
        pr = self.prs[numero]
        if args[1] == 'ready':
            pr['isDraft'] = '--undo' in args
            if pr['isDraft']:
                pr['autoMergeRequest'] = None  # como GitHub: el borrador desactiva el auto-merge
        elif args[1] == 'merge':
            assert not pr['isDraft'], 'GitHub no activa auto-merge en un borrador'
            pr['autoMergeRequest'] = {'mergeMethod': 'SQUASH'}
        elif '--add-label' in args:
            assert set(args[-1].split(',')) <= self.etiquetas, 'gh falla con una etiqueta que no existe'
            pr['labels'] += [{'name': n} for n in args[-1].split(',')]
        elif '--remove-label' in args:
            quitar = args[-1].split(',')
            pr['labels'] = [e for e in pr['labels'] if e['name'] not in quitar]
        return ''

    def estado(self):
        return {n: (p['isDraft'], c.ETIQUETA_CARGA in [e['name'] for e in p['labels']]) for n, p in self.prs.items()}


def libre(flujo):
    return [{'databaseId': 1, 'status': 'completed', 'createdAt': 'x', 'event': 'schedule'}]


def ocupada(flujo):
    return [{'databaseId': 2, 'status': 'queued', 'createdAt': 'x', 'event': 'workflow_dispatch'}]


class CongelarPrAbiertasTest(unittest.TestCase):
    """Caso 6 de la revisión GPT (25/11): el check solo corre al abrir o actualizar la PR, así que una PR verde de
    antes de la carga se fusionaba en mitad de ella. La carga las pasa a borrador y el segador las devuelve."""

    PRS = [
        {'number': 1, 'headRefName': 'fix/algo', 'isDraft': False},
        {'number': 2, 'headRefName': 'feat/borrador-del-autor', 'isDraft': True},
        {'number': 3, 'headRefName': 'automation/reading-catalogue-2026-11-25', 'isDraft': False},
        {'number': 4, 'headRefName': 'fix/urgente', 'isDraft': False, 'labels': ['sin-congelar']},
        {'number': 5, 'headRefName': 'revision/paquete-07', 'isDraft': False},
    ]

    def test_una_pr_verde_de_antes_queda_sin_poder_fusionarse_y_vuelve_al_acabar(self):
        gh = GhFalso(self.PRS)
        self.assertEqual(c.congelar(gh, imprimir=lambda *_: None), [1])
        self.assertEqual(gh.estado()[1], (True, True), 'borrador y marcada')
        self.assertEqual({n: e for n, e in gh.estado().items() if n != 1},
                         {2: (True, False), 3: (False, False), 4: (False, False), 5: (False, False)},
                         'ni el borrador del autor, ni la carga, ni las exentas')
        self.assertEqual(c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0), [1])
        self.assertEqual(gh.estado()[1], (False, False))
        self.assertEqual(gh.estado()[2], (True, False), 'el borrador del autor sigue siéndolo')

    def test_con_otra_carga_en_cola_siguen_congeladas(self):
        gh = GhFalso(self.PRS)
        c.congelar(gh, imprimir=lambda *_: None)
        self.assertEqual(c.descongelar(gh, ocupada, imprimir=lambda *_: None, pausa_s=0), [])
        self.assertEqual(gh.estado()[1], (True, True))

    def test_falla_abierto(self):
        gh = GhFalso(self.PRS + [{'number': 6, 'headRefName': 'fix/otra', 'isDraft': False}], rompe={1})
        salida = []
        self.assertEqual(c.congelar(gh, imprimir=salida.append), [6], 'una PR que falla no para las demás')
        self.assertIn('#1 sin congelar', '\n'.join(salida))

        def roto(*args):
            raise subprocess.CalledProcessError(1, 'gh')
        self.assertEqual(c.congelar(roto, imprimir=lambda *_: None), [])
        self.assertEqual(c.descongelar(roto, libre, imprimir=lambda *_: None, pausa_s=0), [])

    def test_si_falla_el_borrador_la_etiqueta_la_devuelve_igual(self):
        """Etiqueta antes que borrador: descongelar quita la etiqueta aunque la PR no llegara a borrador."""
        gh = GhFalso([{'number': 1, 'headRefName': 'fix/algo', 'isDraft': False, 'labels': [c.ETIQUETA_CARGA]}])
        self.assertEqual(c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0), [1])
        self.assertEqual(gh.estado()[1], (False, False))
        self.assertNotIn(('pr', 'ready', '1'), gh.llamadas, 'no la marca lista si no era borrador')

    def test_el_auto_merge_vuelve_tras_la_noche(self):
        """Caso 1 de la ronda 2: la reparación con auto-merge lo perdía al pasar a borrador."""
        gh = GhFalso([{'number': 7, 'headRefName': 'autorepair/x-1', 'isDraft': False,
                       'autoMergeRequest': {'mergeMethod': 'SQUASH'}},
                      {'number': 8, 'headRefName': 'fix/sin-auto', 'isDraft': False, 'autoMergeRequest': None}])
        c.congelar(gh, imprimir=lambda *_: None)
        self.assertIsNone(gh.prs[7]['autoMergeRequest'])
        self.assertEqual(c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0), [7, 8])
        self.assertTrue(gh.prs[7]['autoMergeRequest'], 'vuelve con auto-merge')
        self.assertIsNone(gh.prs[8]['autoMergeRequest'], 'la que no lo tenía no lo gana')
        self.assertEqual(gh.prs[7]['labels'], [], 'sin etiquetas de congelación')

    def test_si_falla_el_auto_merge_sigue_marcada_para_reintentar(self):
        gh = GhFalso([{'number': 7, 'headRefName': 'autorepair/x-1', 'isDraft': False,
                       'autoMergeRequest': {'mergeMethod': 'SQUASH'}}])
        c.congelar(gh, imprimir=lambda *_: None)

        def merge_roto(*args):
            if args[1] == 'merge':
                raise subprocess.CalledProcessError(1, 'gh')
            return gh(*args)
        self.assertEqual(c.descongelar(merge_roto, libre, imprimir=lambda *_: None, pausa_s=0), [])
        self.assertIn(c.ETIQUETA_AUTO, [e['name'] for e in gh.prs[7]['labels']])
        self.assertEqual(c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0), [7],
                         'la siguiente pasada lo completa')
        self.assertTrue(gh.prs[7]['autoMergeRequest'])

    def test_la_carga_que_tarda_en_aparecer_mantiene_la_congelacion(self):
        """Caso 2 de la ronda 2: A acaba y B ya está despachada, pero el listado aún no la muestra."""
        gh = GhFalso(self.PRS)
        c.congelar(gh, imprimir=lambda *_: None)
        vistas = iter([libre, ocupada])
        pausas = []
        self.assertEqual(c.descongelar(gh, lambda f: next(vistas)(f), imprimir=lambda *_: None,
                                       dormir=pausas.append), [])
        self.assertEqual(pausas, [c.CONFIRMAR_S])
        self.assertEqual(gh.estado()[1], (True, True))

    def test_si_arranca_una_carga_al_descongelar_vuelven_a_borrador(self):
        """CodeRabbit #1671: la carga que arranca se salta las que aún ve en borrador."""
        def roto(_flujo):
            raise subprocess.CalledProcessError(1, 'gh')
        for final in (ocupada, roto):
            with self.subTest(final=final.__name__):
                gh = GhFalso([{**pr, 'autoMergeRequest': {'m': 1} if pr['number'] == 1 else None} for pr in self.PRS])
                c.congelar(gh, imprimir=lambda *_: None)
                vistas, llamadas = [libre, libre, final], []

                def consulta(flujo):
                    llamadas.append(flujo)
                    return vistas[len(llamadas) - 1](flujo)
                self.assertEqual(c.descongelar(gh, consulta, imprimir=lambda *_: None, dormir=lambda _: None), [])
                self.assertEqual(len(llamadas), 3)
                self.assertEqual(gh.estado()[1], (True, True))
                self.assertEqual(gh.estado()[2], (True, False), 'el borrador del autor no se toca')
                c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0)
                self.assertTrue(gh.prs[1]['autoMergeRequest'], 'no pierde el auto-merge')

    def test_una_carga_breve_durante_la_pausa_no_deja_un_borrador_sin_etiqueta(self):
        """CodeRabbit #1671: la lista decía «lista»; una carga la pasó a borrador y acabó antes de la comprobación."""
        gh = GhFalso([{'number': 1, 'headRefName': 'fix/algo', 'isDraft': False, 'labels': [c.ETIQUETA_CARGA]}])
        pausas = []

        def dormir(_s):
            pausas.append(1)
            if len(pausas) == 2:
                gh('pr', 'ready', '1', '--undo')
        self.assertEqual(c.descongelar(gh, libre, imprimir=lambda *_: None, dormir=dormir), [])
        self.assertEqual(gh.estado()[1], (True, True))
        self.assertEqual(c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0), [1])

    def test_si_falla_volver_a_borrador_sigue_marcada_y_sin_auto_merge(self):
        gh = GhFalso([{'number': 1, 'headRefName': 'fix/algo', 'isDraft': False, 'autoMergeRequest': {'m': 1}}])
        c.congelar(gh, imprimir=lambda *_: None)
        vistas, salida = iter([libre, libre, ocupada]), []

        def sin_etiquetar(*args):
            if '--add-label' in args:
                raise subprocess.CalledProcessError(1, 'gh')
            return gh(*args)
        self.assertEqual(c.descongelar(sin_etiquetar, lambda f: next(vistas)(f), imprimir=salida.append,
                                       dormir=lambda _: None), [])
        self.assertEqual(gh.estado()[1], (False, True))
        self.assertIsNone(gh.prs[1]['autoMergeRequest'], 'lista, pero no puede entrar sola')
        self.assertTrue(any('::error::PR #1' in linea for linea in salida))

    def test_carga_que_arranca_al_quitar_etiquetas_vuelve_a_borrador_con_reintentos(self):
        gh = GhFalso([{'number': 1, 'headRefName': 'fix/algo', 'isDraft': False, 'autoMergeRequest': {'m': 1}}])
        c.congelar(gh, imprimir=lambda *_: None)
        vistas, fallos = iter([libre, libre, libre, ocupada]), iter([1, 1])

        def a_ratos(*args):
            if '--add-label' in args and next(fallos, None):
                raise subprocess.CalledProcessError(1, 'gh')
            return gh(*args)
        self.assertEqual(c.descongelar(a_ratos, lambda f: next(vistas)(f), imprimir=lambda *_: None,
                                       dormir=lambda _: None), [])
        self.assertEqual(gh.estado()[1], (True, True))
        c.descongelar(gh, libre, imprimir=lambda *_: None, pausa_s=0)
        self.assertTrue(gh.prs[1]['autoMergeRequest'])

    def test_lo_que_congela_una_carga_tras_la_lista_no_se_suelta(self):
        gh = GhFalso(self.PRS)

        def consulta(flujo):
            c.congelar(gh, imprimir=lambda *_: None)
            return []
        self.assertEqual(c.descongelar(gh, consulta, imprimir=lambda *_: None, pausa_s=0), [])
        self.assertEqual(gh.estado()[1], (True, True))

    def test_la_carga_que_acaba_se_descongela_sin_contarse(self):
        """03/12: las cargas despachadas con GITHUB_TOKEN no avisan al segador; la propia carga descongela al final."""
        import os
        from unittest import mock
        gh = GhFalso(self.PRS)
        c.congelar(gh, imprimir=lambda *_: None)

        def yo(flujo):
            return [{'databaseId': 77, 'status': 'in_progress', 'createdAt': 'x', 'event': 'workflow_dispatch'}]

        def yo_y_otra(flujo):
            return yo(flujo) + ocupada(flujo)
        with mock.patch.dict(os.environ, {'CARGA_PROPIA': ''}):
            self.assertEqual(c.descongelar(gh, yo, imprimir=lambda *_: None, pausa_s=0), [], 'sin id, se cuenta')
        with mock.patch.dict(os.environ, {'CARGA_PROPIA': '77'}):
            self.assertEqual(c.descongelar(gh, yo_y_otra, imprimir=lambda *_: None, pausa_s=0), [],
                             'si despachó otra carga, siguen congeladas')
            self.assertEqual(c.activas(yo, ('radar-clock-refresh.yml',)), [(
                'radar-clock-refresh.yml', 77, 'in_progress', 'x')], 'solo se descuenta en el flujo de la carga')
            self.assertEqual(c.descongelar(gh, yo, imprimir=lambda *_: None, pausa_s=0), [1])
        self.assertEqual(gh.estado()[1], (False, False))
        import yaml
        intake = yaml.safe_load((ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8'))
        pasos = intake['jobs']['intake']['steps']
        nombres = [p.get('name', '') for p in pasos]
        final = pasos[nombres.index('Unfreeze pull requests if this was the last load')]
        self.assertIn('always()', final['if'])
        self.assertEqual(final['env']['CARGA_PROPIA'], '${{ github.run_id }}')
        self.assertIn('app_token.mjs', final['run'])
        self.assertIn('congelar_main.py descongelar', final['run'])
        self.assertGreater(nombres.index(final['name']), nombres.index('Chain the next night batch'),
                           'tras despachar la siguiente: así la ve en cola')
        self.assertGreater(nombres.index(final['name']), nombres.index('Retry a failed night batch'))

    def test_workflows_cableados(self):
        sync = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        segador = (ROOT / '.github/workflows/reading-catalogue-reaper.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/congelar_main.py congelar', sync)
        self.assertLess(sync.index('noche.py abrir'), sync.index('congelar_main.py congelar'))
        tras = segador.split('descongelar:', 1)[1]
        self.assertIn('scripts/congelar_main.py descongelar', tras)
        self.assertNotIn('conclusion', tras.split('steps:', 1)[0], 'como acabe la carga, no solo en rojo')
        self.assertIn('pull-requests: write', tras)
        paso = tras.split('Unfreeze pull requests', 1)[1]
        self.assertIn('app_token.mjs', paso, 'el auto-merge reactivado con GITHUB_TOKEN fusiona sin desplegar (R3-01)')
        self.assertIn('scripts/app_token.mjs', tras.split('steps:', 1)[1].split('- name:', 1)[0])
        self.assertNotIn('GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}', paso)

    def test_una_sola_espera_por_pr(self):
        # 30/11: cada espera ocupa un runner; con dos por PR, siete frenaban la CI de la propia carga.
        esperan = [f.name for f in sorted((ROOT / '.github/workflows').glob('*.yml'))
                   for linea in f.read_text(encoding='utf-8').splitlines()
                   if not linea.lstrip().startswith('#')
                   and linea.rstrip().endswith('scripts/congelar_main.py') and 'run:' in linea]
        self.assertEqual(esperan, ['required-merge-gate.yml'])

    def test_el_final_de_toda_carga_llega_al_segador(self):
        """30/11: las cargas despachadas con GITHUB_TOKEN no emiten workflow_run; 14 PR siguieron en borrador."""
        import yaml
        for flujo in (ROOT / '.github/workflows').glob('*.yml'):
            texto = flujo.read_text(encoding='utf-8')
            self.assertNotIn('gh workflow run reading-catalogue-sync.yml', texto, flujo.name)
            for job in (yaml.safe_load(texto).get('jobs') or {}).values():
                for paso in job.get('steps') or []:
                    if 'despachar_carga.sh' in paso.get('run', ''):
                        self.assertIn('REPARADOR_APP_PRIVATE_KEY', paso['env'], flujo.name)
        segador = yaml.safe_load((ROOT / '.github/workflows/reading-catalogue-reaper.yml').read_text(encoding='utf-8'))
        self.assertIn('schedule', segador.get('on') or segador.get(True))
        self.assertIn("github.event_name != 'workflow_run'", segador['jobs']['descongelar']['if'])
        self.assertIn("github.event_name == 'workflow_run'", segador['jobs']['recoger']['if'])

    def test_el_despacho_usa_la_app_y_si_falla_el_token_del_flujo(self):
        import os
        import shutil
        import subprocess
        import tempfile
        bash = shutil.which('bash')
        if not bash or (os.name == 'nt' and 'system32' in bash.lower()):
            self.skipTest('sin bash')
        for app, falla_app, esperado in (('1', False, ['app']), ('1', True, ['app', 'flujo']), ('', False, ['flujo'])):
            with self.subTest(app=app, falla_app=falla_app), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                shutil.copyfile(ROOT / 'scripts/despachar_carga.sh', tmp / 'despachar_carga.sh')
                guion = '; '.join((
                    'node() { printf app; }',
                    'gh() { echo "$GH_TOKEN $*" >> llamadas; [ "$GH_TOKEN" != app ] || [ -z "$FALLA_APP" ]; }',
                    'export -f node gh', 'bash ./despachar_carga.sh cadena'))
                r = subprocess.run([bash, '-c', guion], cwd=tmp, capture_output=True, text=True, timeout=60,
                                   env={**os.environ, 'GH_TOKEN': 'flujo', 'REPARADOR_APP_ID': app,
                                        'FALLA_APP': '1' if falla_app else '', 'GITHUB_REPOSITORY': 'a/b'})
                self.assertEqual(r.returncode, 0, r.stderr)
                llamadas = (tmp / 'llamadas').read_text().splitlines()
                self.assertEqual([ll.split()[0] for ll in llamadas], esperado)
                self.assertTrue(all('motivo=cadena' in ll for ll in llamadas))



class RelanzarEsperas(unittest.TestCase):
    """Con la congelación rápida, el segador relanza al acabar la carga las puertas que cayeron en la espera."""

    def gh(self, prs, runs, espera):
        import json
        llamadas = []

        def gh(*args):
            llamadas.append(args)
            if args[:2] == ('pr', 'list'):
                return json.dumps(prs)
            if args[:2] == ('run', 'list'):
                sha = args[args.index('--commit') + 1]
                return json.dumps([r for r in runs if r['headSha'] == sha][:1])  # gh: más reciente primero
            if args[0] == 'api' and args[1].endswith('/jobs'):
                return espera[args[1].split('/')[-2]]
            raise AssertionError(args)
        return gh, llamadas

    def pr(self, numero, sha, rama='fix/x', labels=()):
        return {'number': numero, 'headRefName': rama, 'headRefOid': sha, 'labels': [{'name': n} for n in labels]}

    def ejecucion(self, ident, sha, conclusion='failure', attempt=1):
        return {'databaseId': ident, 'headSha': sha, 'status': 'completed', 'conclusion': conclusion, 'attempt': attempt}

    def relanzar(self, prs, runs, espera):
        gh, _ = self.gh(prs, runs, espera)
        relanzadas = []
        hechas = c.relanzar_esperas(gh, lambda *a: relanzadas.append(a), lambda *_: None)
        return hechas, relanzadas

    def test_relanza_solo_la_que_cayo_en_la_espera(self):
        prs = [self.pr(1, 'a'), self.pr(2, 'b'), self.pr(3, 'c'), self.pr(4, 'd')]
        runs = [self.ejecucion(10, 'a'), self.ejecucion(20, 'b'), self.ejecucion(30, 'c', 'success'), self.ejecucion(9, 'd', 'failure')]
        espera = {'10': 'failure', '20': 'success', '9': 'cancelled'}
        hechas, relanzadas = self.relanzar(prs, runs, espera)
        self.assertEqual(hechas, [1])
        self.assertEqual(relanzadas, [('run', 'rerun', '10', '--failed')])

    def test_mira_el_paso_de_espera_no_el_job(self):
        """CI-021: el job también comprueba el lock; si cae el lock, el paso de espera queda skipped y no se relanza."""
        prs = [self.pr(1, 'a'), self.pr(2, 'b')]
        runs = [self.ejecucion(10, 'a'), self.ejecucion(20, 'b')]
        gh, llamadas = self.gh(prs, runs, {'10': 'failure', '20': 'skipped'})
        relanzadas = []
        self.assertEqual(c.relanzar_esperas(gh, lambda *a: relanzadas.append(a), lambda *_: None), [1])
        self.assertEqual(relanzadas, [('run', 'rerun', '10', '--failed')])
        jq = next(a for a in llamadas if a[0] == 'api')[-1]
        self.assertIn(f'select(.name == "{c.JOB_ESPERA}")', jq)
        self.assertIn(f'.steps[] | select(.name == "{c.PASO_ESPERA}") | .conclusion', jq)

    def test_el_paso_y_el_preflight_existen_en_la_puerta(self):
        texto = (Path(__file__).resolve().parents[1] / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8')
        job = texto.split(f'name: {c.JOB_ESPERA}')[1].split('\n  contratos-1:')[0]
        self.assertIn(f'- name: {c.PASO_ESPERA}', job)
        self.assertIn('/tests/test_requirements_lock.py', job)
        self.assertLess(job.index('python3 tests/test_requirements_lock.py'), job.index(f'- name: {c.PASO_ESPERA}'))

    def test_si_falla_la_api_de_jobs_sigue_con_las_demas(self):
        import json
        prs = [self.pr(1, 'a'), self.pr(2, 'b')]

        def gh(*args):
            if args[:2] == ('pr', 'list'):
                return json.dumps(prs)
            if args[:2] == ('run', 'list'):
                sha = args[args.index('--commit') + 1]
                return json.dumps([self.ejecucion(10 if sha == 'a' else 20, sha)])
            if '/runs/10/' in args[1]:
                raise subprocess.CalledProcessError(1, 'gh')
            return 'failure'
        salida = []
        self.assertEqual(c.relanzar_esperas(gh, lambda *a: None, salida.append), [2])
        self.assertTrue(any('PR #1' in s for s in salida))

    def test_vale_la_ultima_puerta_del_commit(self):
        # La más reciente del commit pasó (ya se relanzó): la caída anterior no se toca.
        hechas, _ = self.relanzar([self.pr(1, 'a')], [self.ejecucion(11, 'a', 'success'), self.ejecucion(10, 'a')], {'10': 'failure'})
        self.assertEqual(hechas, [])

    def test_exenta_tras_caer_tambien_se_relanza_y_tope_de_intentos(self):
        # Poner `sin-congelar` después de caer no lanza otra puerta (el workflow no escucha `labeled`).
        prs = [self.pr(2, 'b', labels=('sin-congelar',)), self.pr(3, 'c')]
        runs = [self.ejecucion(20, 'b'), self.ejecucion(30, 'c', attempt=c.MAX_INTENTOS)]
        hechas, _ = self.relanzar(prs, runs, {'20': 'failure', '30': 'failure'})
        self.assertEqual(hechas, [2])

    def test_busca_por_commit_de_cada_pr_sin_ventana_global(self):
        prs = [self.pr(1, 'a')]
        runs = [self.ejecucion(900 + i, f'otra{i}', 'success') for i in range(150)] + [self.ejecucion(10, 'a')]
        gh, llamadas = self.gh(prs, runs, {'10': 'failure'})
        hechas = c.relanzar_esperas(gh, lambda *a: None, lambda *_: None)
        self.assertEqual(hechas, [1])
        lista = next(a for a in llamadas if a[:2] == ('run', 'list'))
        self.assertEqual(lista[lista.index('--commit') + 1], 'a')

    def test_si_gh_falla_no_rompe(self):
        def roto(*args):
            raise subprocess.CalledProcessError(1, 'gh')
        salida = []
        self.assertEqual(c.relanzar_esperas(roto, roto, salida.append), [])
        self.assertIn('No se pudieron mirar', salida[0])

    def test_si_falla_la_consulta_de_una_pr_sigue_con_las_demas(self):
        import json
        prs = [self.pr(1, 'a'), self.pr(2, 'b')]

        def gh(*args):
            if args[:2] == ('pr', 'list'):
                return json.dumps(prs)
            if args[:2] == ('run', 'list'):
                if args[args.index('--commit') + 1] == 'a':
                    raise subprocess.CalledProcessError(1, 'gh')
                return json.dumps([self.ejecucion(20, 'b')])
            return 'failure'
        salida = []
        self.assertEqual(c.relanzar_esperas(gh, lambda *a: None, salida.append), [2])
        self.assertTrue(any('PR #1' in s for s in salida))

    def test_descongelar_relanza_solo_con_main_libre(self):
        gh, _ = self.gh([], [self.ejecucion(10, 'a')], {'10': 'failure'})
        llamadas = []
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        c.descongelar(gh, ocupada, lambda *_: None, lambda s: None, 0, relanzar=lambda *a: llamadas.append(a))
        self.assertEqual(llamadas, [], 'con carga en marcha no se relanza nada')
        gh, _ = self.gh([self.pr(1, 'a')], [self.ejecucion(10, 'a')], {'10': 'failure'})
        c.descongelar(gh, consulta_de({}), lambda *_: None, lambda s: None, 0, relanzar=lambda *a: llamadas.append(a))
        self.assertEqual(llamadas, [('run', 'rerun', '10', '--failed')])

    def test_el_segador_puede_relanzar(self):
        import yaml
        job = yaml.safe_load((ROOT / '.github/workflows/reading-catalogue-reaper.yml').read_text(encoding='utf-8'))['jobs']['descongelar']
        self.assertEqual(job['permissions']['actions'], 'write')
        paso = next(s for s in job['steps'] if 'congelar_main.py descongelar' in s.get('run', ''))
        self.assertIn('TOKEN_RELANZAR', paso['env'])


class SinCiPorBorrador(unittest.TestCase):
    """La carga pasa cada noche las PR a borrador y el segador las devuelve con el token de la App, que sí dispara
    workflows: escuchar ready_for_review/converted_to_draft relanzaría la batería completa de todas las PR
    congeladas sin ningún cambio (CI-029 de la auditoría 06/12, descartado por eso)."""

    def test_ningun_workflow_escucha_el_paso_a_borrador(self):
        import yaml
        prohibidos = {'ready_for_review', 'converted_to_draft'}
        malos = []
        for wf in sorted((ROOT / '.github/workflows').glob('*.y*ml')):
            datos = yaml.safe_load(wf.read_text(encoding='utf-8')) or {}
            on = datos.get(True, datos.get('on'))
            if not isinstance(on, dict):
                continue
            for evento in ('pull_request', 'pull_request_target'):
                filtro = on.get(evento)
                tipos = filtro.get('types') if isinstance(filtro, dict) else None
                if isinstance(tipos, str):
                    tipos = [tipos]
                if prohibidos & set(tipos or ()):
                    malos.append(f'{wf.name}:{evento}')
        self.assertEqual(malos, [])


class SoloLasQueTocanLaCarga(unittest.TestCase):
    """07/12: congelar todas las PR paró 3 h el flujo. Solo esperan las que cambian entradas de los builders; el
    publicador solo invalida la PR de datos por esas (StaleMerge) y el ruleset no exige rama al día."""

    PRS = [
        {'number': 1, 'headRefName': 'fix/datos', 'isDraft': False, 'files': ['README.md', 'data/x.json']},
        {'number': 2, 'headRefName': 'fix/qa', 'isDraft': False, 'files': ['qa/a.mjs', 'tests/test_a.py']},
        {'number': 3, 'headRefName': 'fix/builder', 'isDraft': False, 'files': ['scripts/build-reading.py']},
        {'number': 4, 'headRefName': 'fix/plantilla', 'isDraft': False, 'files': ['recomendaciones/index.html']},
        {'number': 5, 'headRefName': 'fix/enorme', 'isDraft': False, 'files': [f'qa/{i}.js' for i in range(3000)]},
        {'number': 6, 'headRefName': 'fix/vacia', 'isDraft': False, 'files': []},
        {'number': 7, 'headRefName': 'fix/rota', 'isDraft': False, 'files': ['qa/a.mjs']},
    ]

    def test_toca_la_carga(self):
        gh = GhFalso(self.PRS, rompe={7})
        self.assertEqual({n: c.toca_la_carga(n, gh) for n in range(1, 8)},
                         {1: True, 2: False, 3: True, 4: True, 5: True, 6: True, 7: True},
                         'solo la de QA queda libre; ante la duda (3.000, vacía, error de gh) espera')
        self.assertTrue(c.toca_la_carga('', gh), 'sin número de PR (workflow_dispatch) espera')

    def test_la_espera_deja_pasar_la_que_no_toca_la_carga(self):
        gh = GhFalso(self.PRS, rompe={7})
        en_carga = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        salida = []
        self.assertEqual(c.esperar('fix/qa', '', en_carga, lambda s: None, lambda: 0, 0, 10, salida.append,
                                   numero='2', gh=gh), 0)
        self.assertIn('no toca entradas de la carga', '\n'.join(salida))
        for numero in ('1', '3', '7', ''):
            self.assertEqual(c.esperar('fix/x', '', en_carga, lambda s: None, lambda: 0, 0, 10, lambda *_: None,
                                       numero=numero, gh=gh), 1, numero)

    def test_congelar_salta_las_que_no_tocan_la_carga(self):
        gh = GhFalso(self.PRS, rompe={7})
        self.assertEqual(c.congelar(gh, imprimir=lambda *_: None), [1, 3, 4, 5, 6])
        self.assertEqual(gh.estado()[2], (False, False))

    def test_el_matcher_es_el_del_publicador(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('prr', ROOT / 'scripts' / 'publish-radar-refresh.py')
        prr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prr)
        for ruta in ('data/x.json', 'qa/a.mjs', 'scripts/build-reading.py', 'index.html', 'docs/a.md'):
            self.assertEqual(prr.entrada_de_builders(ruta), prr.materializar.entrada(ruta), ruta)

    def test_la_puerta_pasa_el_numero_y_puede_leer_la_pr(self):
        texto = (ROOT / '.github' / 'workflows' / 'required-merge-gate.yml').read_text(encoding='utf-8')
        self.assertIn('PR_NUMBER: ${{ github.event.pull_request.number }}', texto)
        self.assertIn('pull-requests: read', texto)


if __name__ == '__main__':
    unittest.main()
