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
    """El check de la PR ya no espera (03/12): aparca en borrador y sigue, sin ocupar un runner durante la carga."""

    def aparcar(self, consulta, head_ref='fix/algo', etiquetas='', con_auto=False, rompe=()):
        reloj = Reloj()
        salida = []
        gh = GhFalso([{'number': 9, 'headRefName': head_ref, 'isDraft': False}], rompe=rompe)
        rc = c.aparcar(9, head_ref, etiquetas, con_auto, consulta, gh, reloj.dormir, salida.append)
        return rc, reloj.t, '\n'.join(salida), gh

    def test_libre_pasa_enseguida_sin_tocar_la_pr(self):
        rc, t, salida, gh = self.aparcar(consulta_de({}))
        self.assertEqual((rc, t), (0, 0))
        self.assertIn('Main libre', salida)
        self.assertEqual(gh.estado()[9], (False, False))

    def test_con_carga_aparca_en_borrador_sin_esperar(self):
        rc, t, salida, gh = self.aparcar(consulta_de({'reading-catalogue-sync.yml': 'in_progress'}))
        self.assertEqual((rc, t), (0, 0), 'no duerme: el runner queda libre al momento')
        self.assertEqual(gh.estado()[9], (True, True), 'borrador y con la etiqueta que suelta el segador')
        self.assertIn('Main congelado: reading-catalogue-sync.yml', salida)

    def test_el_refresco_del_radar_tambien_congela(self):
        rc, _, salida, gh = self.aparcar(consulta_de({'radar-clock-refresh.yml': 'queued'}))
        self.assertEqual(rc, 0)
        self.assertEqual(gh.estado()[9], (True, True))
        self.assertIn('radar-clock-refresh.yml', salida)

    def test_anota_el_auto_merge_para_reactivarlo(self):
        _, _, _, gh = self.aparcar(consulta_de({'reading-catalogue-sync.yml': 'in_progress'}), con_auto=True)
        self.assertIn(c.ETIQUETA_AUTO, [e['name'] for e in gh.prs[9]['labels']])

    def test_la_pr_de_la_carga_y_las_de_revision_no_se_aparcan(self):
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        for rama in ('automation/reading-catalogue-2026-11-24', 'automation/radar-clock-refresh', 'revision/paquete-06'):
            rc, _, _, gh = self.aparcar(ocupada, head_ref=rama)
            self.assertEqual((rc, gh.estado()[9]), (0, (False, False)), rama)

    def test_etiqueta_de_emergencia(self):
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        self.assertEqual(self.aparcar(ocupada, etiquetas='bug, sin-congelar')[3].estado()[9], (False, False))
        self.assertEqual(self.aparcar(ocupada, etiquetas='sin-congelar-no')[3].estado()[9], (True, True))

    def test_si_no_se_puede_mirar_no_congela(self):
        def roto(flujo):
            raise subprocess.CalledProcessError(1, 'gh')
        rc, t, salida, gh = self.aparcar(roto)
        self.assertEqual((rc, t), (0, c.REINTENTO_S * (c.ERRORES - 1)), 'reintenta antes de abrir')
        self.assertIn('No se pudo mirar', salida)
        self.assertEqual(gh.estado()[9], (False, False))

    def test_un_fallo_suelto_de_gh_no_abre_main_en_plena_carga(self):
        """Caso 7 de la revisión GPT (25/11): un 502 de gh abría main con la carga en marcha."""
        ocupada = consulta_de({'reading-catalogue-sync.yml': 'in_progress'})
        fallos = {'n': 1}

        def a_ratos(flujo):
            if fallos['n']:
                fallos['n'] -= 1
                raise subprocess.CalledProcessError(1, 'gh')
            return ocupada(flujo)
        rc, _, _, gh = self.aparcar(a_ratos)
        self.assertEqual((rc, gh.estado()[9]), (0, (True, True)))

    def test_si_no_se_puede_aparcar_la_puerta_sale_roja(self):
        rc, _, salida, _ = self.aparcar(consulta_de({'reading-catalogue-sync.yml': 'in_progress'}), rompe=(9,))
        self.assertEqual(rc, 1, 'verde y fusionable en plena carga sería peor')
        self.assertIn('No se pudo aparcar', salida)

    def test_lo_aparcado_por_el_radar_no_se_suelta_mientras_siga(self):
        gh = GhFalso([{'number': 9, 'headRefName': 'fix/algo', 'isDraft': True, 'labels': [c.ETIQUETA_CARGA]}])
        radar = consulta_de({'radar-clock-refresh.yml': 'in_progress'})
        self.assertEqual(c.descongelar(gh, radar, imprimir=lambda *_: None, pausa_s=0), [])
        self.assertEqual(gh.estado()[9], (True, True))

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
        vistas = iter([libre, libre, ocupada, ocupada])  # dos flujos por mirada: carga y radar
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
                vistas, llamadas = [libre] * 4 + [final], []  # carga y radar dos veces; el arranque, solo carga

                def consulta(flujo):
                    llamadas.append(flujo)
                    return vistas[len(llamadas) - 1](flujo)
                self.assertEqual(c.descongelar(gh, consulta, imprimir=lambda *_: None, dormir=lambda _: None), [])
                self.assertEqual(len(llamadas), 5)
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
        vistas, salida = iter([libre] * 4 + [ocupada]), []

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
                   and linea.rstrip().endswith('scripts/congelar_main.py aparcar') and 'run:' in linea]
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


if __name__ == '__main__':
    unittest.main()
