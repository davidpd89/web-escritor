import datetime as dt
import os
import re
import importlib.util
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

# 2026-11-16: los tests escribían en el autorepair.log real del equipo (líneas «o/r/pull/9» entre las de la
# noche). Antes de cargar el módulo, todo el estado local va a una carpeta temporal.
os.environ['AUTOREPAIR_ESTADO_DIR'] = tempfile.mkdtemp(prefix='autorepair-test-')

spec = importlib.util.spec_from_file_location('night_autorepair', Path(__file__).resolve().parents[1] / 'scripts' / 'night-autorepair.py')
na = importlib.util.module_from_spec(spec)
spec.loader.exec_module(na)

AHORA = dt.datetime(2026, 11, 9, 7, 0, tzinfo=dt.timezone.utc)


def run(conclusion='failure', attempt=1, horas=2, status='completed'):
    return {'databaseId': 42, 'status': status, 'conclusion': conclusion, 'attempt': attempt, 'url': 'u',
            'createdAt': (AHORA - dt.timedelta(hours=horas)).isoformat().replace('+00:00', 'Z')}


class TelegramRecovery(unittest.TestCase):
    def test_telegram_retries_failed_run_without_test_dispatch(self):
        from unittest.mock import patch
        with patch.object(na, 'sh') as sh:
            na.relanzar('reading-telegram-publish.yml', {'databaseId': 42, 'event': 'schedule'})
        sh.assert_called_once_with(['gh', 'run', 'rerun', '42', '--failed', '--repo', na.GH_REPO], check=True)

    def test_other_workflows_dispatch_current_main(self):
        from unittest.mock import patch
        with patch.object(na, 'sh') as sh:
            na.relanzar('reading-catalogue-sync.yml', {'databaseId': 42})
        sh.assert_called_once_with(['gh', 'workflow', 'run', 'reading-catalogue-sync.yml', '--ref', 'main', '--repo', na.GH_REPO], check=True)


class Decidir(unittest.TestCase):
    def test_primer_fallo_se_relanza(self):
        self.assertEqual(na.decidir(run(), None, AHORA, 0), 'relanzar')

    def test_segundo_fallo_se_repara(self):
        hace3h = (AHORA - dt.timedelta(hours=3)).isoformat()
        self.assertEqual(na.decidir(run(horas=2), {'relanzado': hace3h}, AHORA, 0), 'reparar')

    def test_espera_a_que_aparezca_el_relanzamiento(self):
        # La última sigue siendo la fallida de antes del dispatch: no se relanza otra vez ni se repara.
        hace1h = (AHORA - dt.timedelta(hours=1)).isoformat()
        self.assertEqual(na.decidir(run(horas=2), {'relanzado': hace1h}, AHORA, 0), 'nada')
        # Si el dispatch no apareció en 3 h, se vuelve a lanzar.
        hace4h = (AHORA - dt.timedelta(hours=4)).isoformat()
        self.assertEqual(na.decidir(run(horas=5), {'relanzado': hace4h}, AHORA, 0), 'relanzar')

    def test_limite_diario(self):
        hace3h = (AHORA - dt.timedelta(hours=3)).isoformat()
        self.assertEqual(na.decidir(run(horas=2), {'relanzado': hace3h}, AHORA, na.MAX_INTENTOS_DIA), 'agotado')

    def test_pr_abierta_espera(self):
        hace3h = (AHORA - dt.timedelta(hours=3)).isoformat()
        self.assertEqual(na.decidir(run(), {'pr': 7}, AHORA, 0), 'esperar_pr')
        self.assertEqual(na.decidir(run(horas=2), {'pr': 7, 'pr_cerrada': True, 'relanzado': hace3h}, AHORA, 0), 'reparar')

    def test_verde_olvida(self):
        self.assertEqual(na.decidir(run('success'), {'pr': 7}, AHORA, 0), 'olvidar')
        self.assertEqual(na.decidir(run('success'), None, AHORA, 0), 'nada')

    def test_no_toca_en_curso_cancelado_ni_viejo(self):
        self.assertEqual(na.decidir(run(status='in_progress'), None, AHORA, 0), 'nada')
        self.assertEqual(na.decidir(run('cancelled'), None, AHORA, 0), 'nada')
        self.assertEqual(na.decidir(run(horas=na.VENTANA_H + 1), None, AHORA, 0), 'nada')
        self.assertEqual(na.decidir(None, None, AHORA, 0), 'nada')


    def test_fallo_de_github_nunca_se_repara_con_ia(self):
        hace3h = (AHORA - dt.timedelta(hours=3)).isoformat()
        hace20m = (AHORA - dt.timedelta(minutes=20)).isoformat()
        # Sin infraestructura iría a reparar; con fallo de GitHub solo se reintenta, cada hora como mucho.
        self.assertEqual(na.decidir(run(horas=2), {'relanzado': hace3h}, AHORA, 0, infra=True), 'relanzar')
        self.assertEqual(na.decidir(run(horas=2), {'relanzado': hace20m}, AHORA, 0, infra=True), 'nada')
        self.assertEqual(na.decidir(run(horas=2), {'relanzado': hace3h}, AHORA, na.MAX_INTENTOS_DIA, infra=True), 'relanzar')


class Infraestructura(unittest.TestCase):
    def _jobs(self, jobs):
        from unittest import mock
        return mock.patch.object(na, 'gh_json', return_value={'jobs': jobs})

    def test_sin_trabajos_es_github(self):
        with self._jobs([]):
            self.assertTrue(na.fallo_de_infraestructura(1))

    def test_trabajo_sin_pasos_fallidos_es_github(self):
        with self._jobs([{'conclusion': 'failure', 'steps': []}]):
            self.assertTrue(na.fallo_de_infraestructura(1))

    def test_paso_fallido_es_codigo(self):
        with self._jobs([{'conclusion': 'failure', 'steps': [{'conclusion': 'success'}, {'conclusion': 'failure'}]}]):
            self.assertFalse(na.fallo_de_infraestructura(1))

    def test_solo_un_id_numerico_llega_a_gh(self):
        """S6350: el id viene del estado local; una opción colada (`--repo otro`) no debe llegar a `gh`."""
        self.assertEqual(na.id_ejecucion(43710574822), '43710574822')
        for malo in ('--repo x/y', '1 --web', '', None, '12a'):
            with self.assertRaises(ValueError):
                na.id_ejecucion(malo)
        with self._jobs([]) as gh:
            self.assertFalse(na.fallo_de_infraestructura('--web'))
            gh.assert_not_called()


class Filtros(unittest.TestCase):
    def test_cuota_agotada(self):
        for t in ("You've hit your limit · resets 3am", 'Error: 429 Too Many Requests', 'usage limit reached', "You've exceeded your quota"):
            self.assertTrue(na.sin_cuota(t), t)
        self.assertFalse(na.sin_cuota('AssertionError: 3 != 4'))

    def test_diff_que_apaga_el_sintoma(self):
        self.assertEqual(na.diff_valido('')[0], False)
        self.assertTrue(na.diff_valido('+++ b/x.py\n+    return fixed\n')[0])
        for malo in ('+      continue-on-error: true\n', '+  run: python x.py || true\n', '+@pytest.mark.skip\n', "+test.skip('x')\n"):
            self.assertFalse(na.diff_valido(malo)[0], malo)
        # Quitar un continue-on-error es justo lo contrario: se permite.
        self.assertTrue(na.diff_valido('-      continue-on-error: true\n')[0])

    def test_rotacion_de_cuentas(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual([a[0] for a in na.agentes(Path(d))], ['claude', 'claude-cuenta2', 'codex'])
            self.assertEqual(na.agentes(Path(d))[1][2], {'CLAUDE_CONFIG_DIR': d})
        self.assertEqual([a[0] for a in na.agentes(Path(d) / 'no-existe')], ['claude', 'codex'])

    def test_prompt_lleva_registro_y_reglas(self):
        p = na.prompt_reparacion('x.yml', {'url': 'https://r'}, 'KeyError: isbn')
        for trozo in ('x.yml', 'https://r', 'KeyError: isbn', 'AUTOREPAIR_SUMMARY.md', 'AUTOREPAIR_NOFIX.md', 'No hagas commit'):
            self.assertIn(trozo, p)

class PuertaDejaElArbol(unittest.TestCase):
    def test_lo_que_escribe_la_puerta_no_entra_en_el_arreglo(self):
        with tempfile.TemporaryDirectory() as d:
            wt = Path(d)
            git = lambda *a: subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *a], cwd=wt, check=True,
                                            capture_output=True)
            git('init', '-q'); (wt / 'datos.json').write_text('1'); git('add', '.'); git('commit', '-qm', 'x')
            (wt / 'arreglo.py').write_text('fix'); (wt / 'datos.json').write_text('2'); git('add', '-A')
            (wt / 'datos.json').write_text('escrito por la puerta'); (wt / 'dist.html').write_text('build')
            na.dejar_como_el_indice(wt)
            self.assertEqual((wt / 'datos.json').read_text(), '2')  # el arreglo, no lo de la puerta
            self.assertEqual((wt / 'arreglo.py').read_text(), 'fix')
            self.assertFalse((wt / 'dist.html').exists())


    def test_una_carpeta_huerfana_no_bloquea_el_worktree(self):
        # 10/11: quedó C:/GIT/wt-autorepair-<run> con solo el enlace a node_modules y sin registro en git;
        # `worktree add` falló cada hora con «already exists» y atlas no volvió a repararse.
        import os, subprocess
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); repo = d / 'repo'; repo.mkdir(); vivo = d / 'node_modules_vivo'; vivo.mkdir()
            (vivo / 'paquete.js').write_text('no se borra')
            git = lambda *a: subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *a], cwd=repo,
                                            check=True, capture_output=True)
            git('init', '-q'); (repo / 'a').write_text('1'); git('add', '.'); git('commit', '-qm', 'x')
            wt = d / 'wt-autorepair-1'; wt.mkdir()
            # Lo que dejó de verdad: el enlace propio y el de la línea base de local-ci, con su venv.
            base = wt / '.local' / 'local-ci' / 'main'; base.mkdir(parents=True); (base / 'venv.txt').write_text('x')
            for enlace in (wt / 'node_modules', base / 'node_modules'):
                if os.name == 'nt':
                    subprocess.run(['cmd', '/c', 'mklink', '/J', str(enlace), str(vivo)], check=True, capture_output=True)
                else:
                    enlace.symlink_to(vivo)
            original = na.sh
            na.sh = lambda args, cwd=None, **k: original(args, cwd=cwd or repo, **k)
            try:
                na.quitar_worktree(wt)
            finally:
                na.sh = original
            self.assertFalse(wt.exists())
            self.assertEqual((vivo / 'paquete.js').read_text(), 'no se borra')
            git('worktree', 'add', '-q', '-b', 'r', str(wt), 'HEAD')
            self.assertTrue((wt / 'a').exists())
            git('worktree', 'remove', '--force', str(wt))

class PuertaDelArreglo(unittest.TestCase):
    REGISTRO = (
        "subprocess.CalledProcessError: Command '('/opt/hostedtoolcache/Python/3.12/x64/bin/python', "
        "'scripts/check-reading-data.py')' returned non-zero exit status 1.\n"
        "FAIL: test_sin_gritos (test_reading_editorial_shouting.PublishedCatalogueTests.test_sin_gritos)\n")

    def test_pasos_fallidos_saca_el_script_y_el_modulo_de_test(self):
        self.assertEqual(na.pasos_fallidos(self.REGISTRO), [
            'python scripts/check-reading-data.py',
            'python -m unittest discover -s tests -p test_reading_editorial_shouting.py'])

    def test_decide_por_el_codigo_de_salida_no_por_el_texto(self):
        # 10/11: «0 fallos nuevos» en el texto con salida 1 no puede pasar, y salida 0 pasa diga lo que diga.
        self.assertFalse(na.veredicto_puerta(1, '0 fallos nuevos')[0])
        self.assertTrue(na.veredicto_puerta(0, '3 bien')[0])

    def test_sin_verificar_pasa_salvo_si_es_el_paso_que_fallo(self):
        ajeno = '  sin verificar (agotó 900 s): node qa/otra.mjs\n9 bien, 0 fallos nuevos, 1 sin verificar'
        propio = '  sin verificar (agotó 900 s): python scripts/check-reading-data.py\n9 bien, 0 fallos nuevos, 1 sin verificar'
        pasos = na.pasos_fallidos(self.REGISTRO)
        self.assertTrue(na.veredicto_puerta(2, ajeno, pasos)[0])
        self.assertFalse(na.veredicto_puerta(2, propio, pasos)[0])

    def test_el_siguiente_agente_parte_del_arreglo_anterior(self):
        p = na.prompt_continuar('BASE', 'claude', '## python x.py\nAssertionError')
        self.assertIn('Intento anterior (claude)', p)
        self.assertIn('AssertionError', p)
        # Un tercer intento sustituye la sección, no la acumula.
        p2 = na.prompt_continuar(p, 'claude-cuenta2', 'otro fallo')
        self.assertEqual(p2.count('## Intento anterior'), 1)
        self.assertTrue(p2.startswith('BASE'))


class PublicacionesLocales(unittest.TestCase):
    """Los textos fallaron tres noches (09-11/11) sin que nadie lo viera: solo se vigilaban workflows de GitHub."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.carpeta = Path(self.tmp.name)
        self.log = self.carpeta / 'publish.log'
        self.log.write_text('construyendo\nAssertionError: 17 metas de más de 160 caracteres\n', encoding='utf-8')
        self.addCleanup(self.tmp.cleanup)

    def test_vigilado_deja_exito(self):
        with na.estado_local.vigilado('publicacion-textos', self.log, ['py', 'x.py', 'publish'], self.carpeta, self.carpeta):
            self.assertEqual(na.estado_local.leer('publicacion-textos', self.carpeta)['status'], 'in_progress')
        r = na.estado_local.leer('publicacion-textos', self.carpeta)
        self.assertEqual((r['status'], r['conclusion']), ('completed', 'success'))

    def test_vigilado_aplazada_queda_neutral_y_no_borra_el_estado_previo(self):
        """Revisión de #1612: una publicación aplazada no publicó nada; no puede constar como éxito."""
        with na.estado_local.vigilado('publicacion-textos', self.log, ['py', 'x.py', 'publish'], self.carpeta, self.carpeta) as r:
            r['conclusion'] = 'neutral'
        r = na.estado_local.leer('publicacion-textos', self.carpeta)
        self.assertEqual((r['status'], r['conclusion']), ('completed', 'neutral'))
        ahora = dt.datetime.fromisoformat(r['createdAt'])
        self.assertEqual(na.decidir(r, {'intentos': 1}, ahora, 1), 'nada')  # ni 'olvidar' ni 'reparar'

    def test_vigilado_deja_fallo_con_registro_y_traza(self):
        with self.assertRaises(SystemExit):
            with na.estado_local.vigilado('publicacion-textos', self.log, ['py', 'x.py', 'publish'], self.carpeta, self.carpeta):
                raise SystemExit(1)
        r = na.estado_local.leer('publicacion-textos', self.carpeta)
        self.assertEqual(r['conclusion'], 'failure')
        self.assertIn('17 metas', r['registro'])
        self.assertIn('SystemExit', r['registro'])
        self.assertIn('17 metas', na.registro_fallo(r['databaseId'], run=r))

    def test_la_vigilancia_incluye_los_qa_de_main(self):
        salida = (f'{na.MAIN_REF}:.github/workflows/findability-browser-qa.yml\n'
                  f'{na.MAIN_REF}:.github/workflows/main-contratos.yml\n')
        llamadas, original = [], na.sh
        na.sh = lambda args, **kw: llamadas.append(list(args)) or subprocess.CompletedProcess(args, 0, salida, '')
        try:
            self.assertEqual(na.flujos_qa_main(), ['findability-browser-qa.yml'])
        finally:
            na.sh = original
        self.assertIn(na.MARCA_QA_MAIN, llamadas[0])

    def test_todo_qa_partido_lleva_la_marca(self):
        """ADR 0003/0005: sin la marca, el rojo en main de un QA que no corre en la PR pasaría sin reparar."""
        import test_qa_tras_fusion as adr5
        sin_marca = [f.name for f in adr5.vigilados() if na.MARCA_QA_MAIN not in f.read_text(encoding='utf-8')]
        self.assertEqual(sin_marca, [])

    def test_la_vigilancia_incluye_las_locales(self):
        with na.estado_local.vigilado('publicacion-amazon', self.log, ['py'], self.carpeta, self.carpeta):
            pass
        self.assertEqual(na.flujos_locales(self.carpeta), ['local:publicacion-amazon'])
        viejo, na.estado_local.LOCALES = na.estado_local.LOCALES, self.carpeta
        try:
            r = na.ultima_ejecucion('local:publicacion-amazon')
        finally:
            na.estado_local.LOCALES = viejo
        self.assertEqual(r['conclusion'], 'success')

    def test_decidir_entiende_la_fecha_local(self):
        r = {'status': 'completed', 'conclusion': 'failure', 'databaseId': 'x',
             'createdAt': (AHORA - dt.timedelta(hours=1)).isoformat(timespec='seconds')}
        self.assertEqual(na.decidir(r, None, AHORA, 0), 'relanzar')

    def test_rama_y_carpeta_validas(self):
        self.assertEqual(na.ident('local:publicacion-textos-2026-11-11T19:00:00+00:00'),
                         'local-publicacion-textos-2026-11-11T19-00-00-00-00')

    def test_relanzar_local_actualiza_a_main_y_lanza_el_mismo_comando(self):
        llamadas, lanzados = [], []
        sh, popen = na.sh, na.subprocess.Popen
        na.sh = lambda args, **kw: llamadas.append((args, kw.get('cwd')))
        na.subprocess.Popen = lambda argv, **kw: lanzados.append((argv, kw['cwd']))
        try:
            na.relanzar('local:publicacion-textos', {'argv': ['py', '-u', 'x.py', 'publish'], 'cwd': str(self.carpeta),
                                                      'registro_ruta': str(self.log)})
        finally:
            na.sh, na.subprocess.Popen = sh, popen
        self.assertEqual([a[:3] for a, _ in llamadas], [['git', 'fetch', '-q'], ['git', 'checkout', '-q']])
        self.assertEqual(lanzados, [(['py', '-u', 'x.py', 'publish'], self.carpeta)])
        self.assertIn('relanzada por la autorreparación', self.log.read_text(encoding='utf-8'))


class Historial(unittest.TestCase):
    """11/11: el segundo agente no sabía que el arreglo del primero ya estaba en main y repitió la hipótesis falsa."""

    def test_el_prompt_lleva_los_intentos_y_cuestiona_la_premisa(self):
        historial = [{'fecha': '2026-11-11T03:00', 'agente': 'claude', 'pr': 1270, 'titulo': 'Reconocer la propuesta del bot',
                      'resultado': 'mergeada; se relanza el flujo para comprobarla'}]
        p = na.prompt_reparacion('reading-catalogue-sync.yml', run(), 'Refusing to replace', historial, '\nPR abiertas: #1268')
        self.assertIn('PR #1270', p)
        self.assertIn('YA ESTÁ EN MAIN', p)
        self.assertIn('#1268', p)
        self.assertIn('falle sin tu arreglo', p)
        self.assertNotIn('YA ESTÁ EN MAIN', na.prompt_reparacion('x.yml', run(), 'r'))

    def test_registrar_intento(self):
        e = {}
        na.registrar_intento(e, {'pr': 7, 'agente': 'claude', 'titulo': 'T'}, run(), AHORA)
        self.assertFalse(e['pr_cerrada'])
        self.assertEqual(e['historial'][-1]['resultado'], 'PR abierta con auto-merge')
        na.anotar(e, 'CI rojo en la PR: python-tests')
        na.registrar_intento(e, {'fallido': True}, run(), AHORA)
        self.assertTrue(e['pr_cerrada'])
        self.assertNotIn('pr', e)
        self.assertEqual([h['resultado'][:7] for h in e['historial']], ['CI rojo', 'ninguna'])
        for _ in range(20):
            na.registrar_intento(e, {'sin_arreglo': 'es de GitHub', 'agente': 'codex'}, run(), AHORA)
        self.assertEqual(len(e['historial']), na.HISTORIAL_MAX)


class PrAtascada(unittest.TestCase):
    """Antes una PR de reparación en rojo dejaba el flujo en «esperar_pr» para siempre."""

    def pr(self, minutos, *checks):
        return {'createdAt': (AHORA - dt.timedelta(minutes=minutos)).isoformat().replace('+00:00', 'Z'),
                'statusCheckRollup': [{'__typename': 'CheckRun', 'name': n, 'status': s, 'conclusion': c, 'workflowName': 'CI'}
                                      for n, s, c in checks]}

    def test_rojo_terminado_se_cierra(self):
        self.assertIn('python-tests', na.pr_atascada(self.pr(40, ('python-tests', 'COMPLETED', 'FAILURE'),
                                                             ('lint', 'COMPLETED', 'SUCCESS')), AHORA))

    def test_aun_corriendo_o_reciente_espera(self):
        self.assertEqual(na.pr_atascada(self.pr(40, ('a', 'COMPLETED', 'FAILURE'), ('b', 'IN_PROGRESS', None)), AHORA), '')
        self.assertEqual(na.pr_atascada(self.pr(10, ('a', 'COMPLETED', 'FAILURE')), AHORA), '')
        self.assertEqual(na.pr_atascada(self.pr(60, ('a', 'COMPLETED', 'SUCCESS')), AHORA), '')

    def test_revisor_externo_en_rojo_no_cierra(self):
        pr = self.pr(40, ('python-tests', 'COMPLETED', 'SUCCESS'))
        pr['statusCheckRollup'] += [{'__typename': 'StatusContext', 'context': 'DeepSource: Python', 'state': 'FAILURE'},
                                    {'__typename': 'CheckRun', 'name': 'SonarCloud Code Analysis', 'status': 'COMPLETED',
                                     'conclusion': 'FAILURE', 'workflowName': ''}]
        self.assertEqual(na.pr_atascada(pr, AHORA), '')

    def test_caduca(self):
        self.assertTrue(na.pr_atascada(self.pr(na.PR_CADUCA_H * 60 + 1, ('b', 'IN_PROGRESS', None)), AHORA))


class Pasada(unittest.TestCase):
    def setUp(self):
        self.estado, self.hechos = {}, []
        guardar = {k: getattr(na, k) for k in ('cargar_estado', 'guardar_estado', 'actions_caido', 'ultima_ejecucion',
                                                'gh_json', 'sh', 'relanzar', 'avisar', 'log', 'ingesta_en_marcha',
                                                'fallo_de_infraestructura')}
        self.addCleanup(lambda: [setattr(na, k, v) for k, v in guardar.items()])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        na.ESTADO_DIR = Path(tmp.name)   # pasada(solo=INGESTA) llama a vigia_carga: nunca con el estado real (CodeRabbit #1339)
        na.cargar_estado = lambda: self.estado
        na.guardar_estado = lambda e: None
        na.actions_caido = lambda: ''
        na.log = lambda m: None
        na.ingesta_en_marcha = lambda: False
        na.relanzar = lambda f, r: self.hechos.append(('relanzar', f))
        na.avisar = lambda f, r, h, i=None: self.hechos.append(('avisar', f)) or 99
        na.sh = lambda args, **kw: self.hechos.append(tuple(args[:3]))

    def test_pr_mergeada_relanza_y_lo_anota(self):
        self.estado['local:publicacion-textos'] = {'pr': 5, 'historial': [{'resultado': 'PR abierta con auto-merge'}]}
        na.ultima_ejecucion = lambda f: run()
        na.gh_json = lambda *a: {'state': 'MERGED'}
        na.pasada(solo='local:publicacion-textos')
        self.assertIn(('relanzar', 'local:publicacion-textos'), self.hechos)
        self.assertTrue(self.estado['local:publicacion-textos']['historial'][-1]['resultado'].startswith('mergeada'))

    def test_pr_en_rojo_se_cierra_y_libera_el_flujo(self):
        self.estado['x.yml'] = {'pr': 5, 'historial': [{'resultado': 'PR abierta con auto-merge'}]}
        na.ultima_ejecucion = lambda f: run(status='in_progress')
        creada = (AHORA - dt.timedelta(hours=5)).isoformat()
        na.gh_json = lambda *a: {'state': 'OPEN', 'createdAt': creada, 'statusCheckRollup': []}
        na.pasada(solo='x.yml')
        self.assertIn(('gh', 'pr', 'close'), self.hechos)
        self.assertTrue(self.estado['x.yml']['pr_cerrada'])

    def test_pr_ajena_en_rojo_no_se_cierra(self):
        """La PR que ya traía el arreglo es de otro: se deja de esperar, pero nunca se cierra."""
        self.estado['x.yml'] = {'pr': 5, 'duplicada': True, 'historial': [{'resultado': 'arreglo igual'}]}
        na.ultima_ejecucion = lambda f: run(status='in_progress')
        creada = (AHORA - dt.timedelta(hours=5)).isoformat()
        na.gh_json = lambda *a: {'state': 'OPEN', 'createdAt': creada, 'statusCheckRollup': []}
        na.pasada(solo='x.yml')
        self.assertNotIn(('gh', 'pr', 'close'), self.hechos)
        self.assertTrue(self.estado['x.yml']['pr_cerrada'])
        self.assertIn('ajena', self.estado['x.yml']['historial'][-1]['resultado'])

    def test_error_al_crear_pr_cuenta_y_no_repite_sin_limite(self):
        from unittest.mock import patch
        hoy = dt.datetime.now(dt.timezone.utc)
        self.estado['x.yml'] = {'relanzado': (hoy - dt.timedelta(hours=3)).isoformat()}
        na.ultima_ejecucion = lambda f: {**run(), 'createdAt': (hoy - dt.timedelta(hours=1)).isoformat()}
        na.fallo_de_infraestructura = lambda i: False
        with patch.object(na, 'reparar', side_effect=RuntimeError('No commits between main and repair')) as reparar:
            for _ in range(na.MAX_INTENTOS_DIA + 2):
                na.pasada(solo='x.yml')
        self.assertEqual(reparar.call_count, na.MAX_INTENTOS_DIA)
        self.assertEqual(len(self.estado['x.yml']['intentos']), na.MAX_INTENTOS_DIA)
        self.assertIn('No commits', self.estado['x.yml']['historial'][-1]['resultado'])
        self.assertEqual(self.hechos.count(('avisar', 'x.yml')), 1)

    def test_agotado_avisa_una_vez_al_dia(self):
        hoy = dt.datetime.now(dt.timezone.utc)
        self.estado['x.yml'] = {'relanzado': (hoy - dt.timedelta(hours=3)).isoformat(),
                                'intentos': [hoy.isoformat()] * na.MAX_INTENTOS_DIA, 'pr_cerrada': True}
        na.ultima_ejecucion = lambda f: {**run(), 'createdAt': (hoy - dt.timedelta(hours=1)).isoformat()}
        na.fallo_de_infraestructura = lambda i: False
        na.pasada(solo='x.yml')
        na.pasada(solo='x.yml')
        self.assertEqual(self.hechos.count(('avisar', 'x.yml')), 1)
        self.assertEqual(self.estado['x.yml']['issue'], 99)


class CerrojoDeProceso(unittest.TestCase):
    """El cerrojo es del proceso: otro no entra mientras vive, y entra en cuanto muere, sin esperar caducidad."""

    SOSTENER = ('import importlib.util, sys, time\n'
                'spec = importlib.util.spec_from_file_location("na", sys.argv[1])\n'
                'na = importlib.util.module_from_spec(spec); spec.loader.exec_module(na)\n'
                'f = na.tomar_cerrojo(sys.argv[2]); print("dentro" if f else "fuera", flush=True)\n'
                'time.sleep(60)\n')

    def test_otro_proceso_no_entra_y_entra_al_morir_el_primero(self):
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'night-autorepair.py'
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'lock'
            primero = subprocess.Popen([sys.executable, '-c', self.SOSTENER, str(script), str(ruta)],
                                       stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(primero.stdout.readline().strip(), 'dentro')
                self.assertIsNone(na.tomar_cerrojo(ruta))
            finally:
                primero.kill()
                primero.wait()
                primero.stdout.close()
            # Muerto sin borrar el fichero: se entra sin esperar caducidad. Windows suelta el cerrojo de un proceso
            # matado de forma asíncrona (sin plazo documentado): se dan unos segundos, no las 6 h de antes.
            import time
            limite = time.monotonic() + 5
            f = na.tomar_cerrojo(ruta)
            while f is None and time.monotonic() < limite:
                time.sleep(0.1)
                f = na.tomar_cerrojo(ruta)
            self.assertIsNotNone(f)
            f.close()

    def test_cerrar_lo_suelta(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / 'lock'
            f = na.tomar_cerrojo(ruta)
            self.assertIsNotNone(f)
            f.close()
            g = na.tomar_cerrojo(ruta)
            self.assertIsNotNone(g)
            g.close()


class AgenteSinEscritura(unittest.TestCase):
    """El agente no puede empujar: el push lo hace el orquestador tras la puerta local."""

    def test_el_agente_no_puede_empujar_y_el_orquestador_si(self):
        import os, subprocess
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            git = lambda *a, env=None, cwd=tmp / 'wt': subprocess.run(['git', *a], cwd=cwd, capture_output=True, text=True,
                                                                     env={**os.environ, **(env or {})}, check=False)  # el push del agente debe fallar
            git('init', '-q', '--bare', str(tmp / 'remoto.git'), cwd=tmp)
            git('clone', '-q', str(tmp / 'remoto.git'), str(tmp / 'wt'), cwd=tmp)
            (tmp / 'wt' / 'a.txt').write_text('x')
            git('add', 'a.txt')
            git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x')
            agente = git('push', '-q', 'origin', 'HEAD:main', env=na.sin_escritura(tmp / 'gh'))
            self.assertNotEqual(agente.returncode, 0)
            self.assertEqual(git('push', '-q', 'origin', 'HEAD:main').returncode, 0)

    def test_el_lanzador_programado_copia_todos_los_modulos_locales(self):
        """Codex/CodeRabbit en #1322: el .cmd solo copiaba night-autorepair.py y un import local nuevo
        (ci_checks) tumbaba la vigilancia programada con ModuleNotFoundError."""
        import re
        scripts = Path(__file__).resolve().parents[1] / 'scripts'
        fuente = (scripts / 'night-autorepair.py').read_text(encoding='utf-8')
        locales = {m for m in re.findall(r'^(?:import|from) (\w+)', fuente, re.M) if (scripts / f'{m}.py').exists()}
        lanzador = (scripts / 'night-autorepair.cmd').read_text(encoding='utf-8')
        copiados = set(re.search(r'for %%M in \(([^)]*)\)', lanzador).group(1).split())
        self.assertTrue(locales)
        self.assertLessEqual(locales | {'night-autorepair'}, copiados)

    def test_el_traspaso_al_lanzador_fresco_va_dentro_del_if(self):
        """Codex P1 (#1680): en cmd, `if cond set X& lanzador` corta el if en el `&` y el lanzador fresco, que ya tiene
        AUTOREPAIR_FRESCO, se volveria a llamar a si mismo sin fin y la vigilancia horaria no llegaria a Python.
        Comprobacion estatica: se ejecuta en cualquier sistema, no solo en Windows."""
        lanzador = (Path(__file__).resolve().parents[1] / 'scripts/night-autorepair.cmd').read_text(encoding='utf-8')
        lineas = [linea.strip() for linea in lanzador.splitlines()]
        sueltas = [linea for linea in lineas if 'lanzador-main.cmd' in linea and '>' not in linea and not linea.startswith('rem')]
        self.assertEqual(len(sueltas), 1, sueltas)
        i = lineas.index(sueltas[0])
        self.assertEqual(lineas[i - 2], 'if not defined AUTOREPAIR_FRESCO (', lineas[i - 3:i + 2])
        self.assertEqual(lineas[i + 1], ')')
        for linea in lineas:
            if linea.startswith('if ') and '& ' in linea:
                self.fail(f'un `if` de una linea con & deja lo que sigue fuera de la condicion: {linea}')

    def test_el_lanzador_se_guarda_con_crlf(self):
        """11/12: la copia instalada lo trae con `git show origin/main:` (el blob, sin conversion de .gitattributes);
        con LF `cmd` rompia sus bloques multilinea («"not" no se reconoce») y la tarea salia con 1 en 0 s."""
        raiz = Path(__file__).resolve().parents[1]
        datos = (raiz / 'scripts/night-autorepair.cmd').read_bytes()
        self.assertIn(b'\r\n', datos)
        self.assertNotIn(b'\n', datos.replace(b'\r\n', b''))
        self.assertIn('scripts/night-autorepair.cmd -text', (raiz / '.gitattributes').read_text(encoding='utf-8'))

    @unittest.skipUnless(os.name == 'nt', 'el lanzador es un .cmd')
    def test_el_lanzador_no_falla_si_otra_pasada_tiene_abierto_el_log(self):
        """11/12 (tarea con resultado 1 a las 11:20): una pasada de 4 h mantenia abierto salida.log, Windows negaba el
        `>>` a las siguientes y la tarea salia con 1 antes de llegar al cerrojo de Python, que responde con 0."""
        import ctypes
        carpeta = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        fuente = (Path(__file__).resolve().parents[1] / 'scripts/night-autorepair.cmd').read_text(encoding='utf-8')
        cola = fuente[fuente.index('set "LOG='):]
        # Con LF, como lo entrega `git show origin/main:...` al lanzador: en cmd los bloques multilinea fallan asi.
        (carpeta / 'lanzador.cmd').write_bytes(('@echo off\nset "DIR=' + str(carpeta) + '"\n' + cola.replace('\r\n', '\n')).encode())
        (carpeta / 'night-autorepair.py').write_text('print("pasada")\nimport sys\nsys.exit(7)\n', encoding='utf-8')
        ejecutar = lambda: subprocess.run(['cmd', '/c', str(carpeta / 'lanzador.cmd')], capture_output=True)
        self.assertEqual(ejecutar().returncode, 7)  # log libre: el codigo es el de Python
        self.assertIn('pasada', (carpeta / 'salida.log').read_text())
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        asa = kernel.CreateFileW(str(carpeta / 'salida.log'), 0x40000000, 0, None, 3, 0x80, None)  # sin compartir
        self.assertNotEqual(asa, ctypes.c_void_p(-1).value)
        try:
            self.assertEqual(ejecutar().returncode, 7)  # log ocupado: sigue llegando a Python, no sale con 1
        finally:
            kernel.CloseHandle(ctypes.c_void_p(asa))
        self.assertIn('pasada', (carpeta / 'salida-ocupada.log').read_text())

    @unittest.skipUnless(os.name == 'nt', 'el lanzador es un .cmd')
    def test_una_copia_instalada_vieja_ejecuta_el_lanzador_de_main(self):
        """18/11-30/11: la copia instalada no copiaba turno_issues ni gh_listas y la vigilancia murio cada hora."""
        base = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        git = lambda *a, cwd: subprocess.run(['git', *a], cwd=cwd, check=True, capture_output=True)
        origen, repo = base / 'origen', base / 'repo'
        (origen / 'scripts').mkdir(parents=True)
        fuente = (Path(__file__).resolve().parents[1] / 'scripts/night-autorepair.cmd').read_bytes()
        (base / 'instalado.cmd').write_bytes(fuente)
        for salto in (b'\n', b'\r\n'):  # git show da LF o CRLF segun el checkout que lo publico
            nuevo = fuente.replace(b'\r\n', b'\n').replace(b'gh_listas)', b'gh_listas modulo_nuevo)')
            self.assertIn(b'modulo_nuevo', nuevo)
            (origen / 'scripts/night-autorepair.cmd').write_bytes(nuevo.replace(b'\n', salto))
            lista = re.search(rb'for %%M in \(([^)]*)\)', nuevo).group(1).decode().split()
            for m in lista:
                (origen / f'scripts/{m}.py').write_text('', encoding='utf-8')
            (origen / 'scripts/night-autorepair.py').write_text(
                'import sys, modulo_nuevo\nsys.exit(7 if sys.argv[1:] == ["uno", "dos"] else 8)\n', encoding='utf-8')
            if not (origen / '.git').exists():
                git('init', '-q', '-b', 'main', '.', cwd=origen)
                git('config', 'core.autocrlf', 'false', cwd=origen)
            git('add', '.', cwd=origen)
            git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x', cwd=origen)
            if not repo.exists():
                git('clone', '-q', str(origen), str(repo), cwd=base)
            env = {k: v for k, v in os.environ.items() if k != 'AUTOREPAIR_FRESCO'}
            r = subprocess.run(['cmd', '/c', str(base / 'instalado.cmd'), 'uno', 'dos'], capture_output=True,
                               env={**env, 'AUTOREPAIR_REPO': str(repo), 'LOCALAPPDATA': str(base)})
            self.assertEqual(r.returncode, 7, (salto, r.stdout, r.stderr))

    def test_gh_queda_sin_sesion(self):
        env = na.sin_escritura(Path(tempfile.mkdtemp()) / 'gh')
        self.assertEqual(env['GH_TOKEN'], '')
        self.assertTrue(Path(env['GH_CONFIG_DIR']).is_dir())
        self.assertEqual(list(Path(env['GH_CONFIG_DIR']).iterdir()), [])


class CambiosDel15Nov(unittest.TestCase):
    """15/11: la carga se relanzó idéntica, la puerta rechazó todo arreglo y nadie vigiló la carga perdida."""

    def setUp(self):
        self.estado, self.hechos = {}, []
        nombres = ('cargar_estado', 'guardar_estado', 'actions_caido', 'ultima_ejecucion', 'gh_json', 'sh',
                   'relanzar', 'avisar', 'log', 'ingesta_en_marcha', 'fallo_de_infraestructura', 'reparar',
                   'registro_fallo', 'ESTADO_DIR', 'codigo_nuevo_en_main')
        self.originales = guardar = {k: getattr(na, k) for k in nombres}
        self.addCleanup(lambda: [setattr(na, k, v) for k, v in guardar.items()])
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        na.ESTADO_DIR = Path(tmp.name)   # vigia_carga toma lock-vigia: nunca en el estado real
        na.cargar_estado = lambda: self.estado
        na.guardar_estado = lambda e: None
        na.actions_caido = lambda: ''
        na.log = lambda m: None
        na.ingesta_en_marcha = lambda: False
        na.fallo_de_infraestructura = lambda i: False
        na.relanzar = lambda f, r: self.hechos.append(('relanzar', f))
        na.sh = lambda args, **kw: self.hechos.append(tuple(args[:3]))
        na.reparar = lambda f, r, d, h=None, auto=True: self.hechos.append(('reparar', f, auto)) or {'pr': 7}

    @staticmethod
    def carga():
        hoy = dt.datetime.now(dt.timezone.utc)
        return {**run(), 'headSha': 'abc123456', 'createdAt': (hoy - dt.timedelta(minutes=30)).isoformat()}

    def test_carga_sin_codigo_nuevo_en_main_se_repara_en_vez_de_relanzar(self):
        na.ultima_ejecucion = lambda f: self.carga()
        na.codigo_nuevo_en_main = lambda sha: []
        na.pasada(solo=na.INGESTA)
        self.assertNotIn(('relanzar', na.INGESTA), self.hechos)
        self.assertIn(('reparar', na.INGESTA, True), self.hechos)

    def test_carga_con_arreglo_en_main_se_relanza(self):
        na.ultima_ejecucion = lambda f: self.carga()
        na.codigo_nuevo_en_main = lambda sha: ['qa/reading-catalogue-browser.mjs']
        na.pasada(solo=na.INGESTA)
        self.assertIn(('relanzar', na.INGESTA), self.hechos)

    def test_con_la_carga_en_marcha_se_repara_sin_auto_merge_y_se_activa_despues(self):
        hoy = dt.datetime.now(dt.timezone.utc)
        self.estado['x.yml'] = {'relanzado': (hoy - dt.timedelta(hours=3)).isoformat()}
        na.ultima_ejecucion = lambda f: {**run(), 'createdAt': (hoy - dt.timedelta(hours=1)).isoformat()}
        na.ingesta_en_marcha = lambda: True
        na.reparar = lambda f, r, d, h=None, auto=True: self.hechos.append(('reparar', f, auto)) or \
            {'pr': 7, 'auto_pendiente': not auto}
        na.pasada(solo='x.yml')
        self.assertIn(('reparar', 'x.yml', False), self.hechos)
        self.assertTrue(self.estado['x.yml'].get('auto_pendiente'))
        na.ingesta_en_marcha = lambda: False
        na.gh_json = lambda *a: {'state': 'OPEN', 'createdAt': hoy.isoformat(), 'statusCheckRollup': []}
        na.pasada(solo='x.yml')
        self.assertIn(('gh', 'pr', 'merge'), self.hechos)
        self.assertNotIn('auto_pendiente', self.estado['x.yml'])

    def test_registro_de_la_carga_trae_el_fallo_de_la_qa_hija(self):
        na.registro_fallo = lambda run_id, lineas=250, run=None: f'error real {run_id}'
        texto = 'RuntimeError: recommendations-browser-qa.yml failed (555)\nrecommendations-browser-qa.yml failed (555)'
        hijo = na.registro_qa_hijo(texto)
        self.assertIn('error real 555', hijo)
        self.assertEqual(hijo.count('error real'), 1)

    def vigia_preparado(self, tmp):
        na.ESTADO_DIR = Path(tmp)
        self.ahora = dt.datetime(2026, 11, 15, 3, 0, tzinfo=dt.timezone.utc)
        ayer = self.ahora - dt.timedelta(days=1)
        na.ultima_ejecucion = lambda f: {**run(conclusion='success'), 'createdAt': ayer.isoformat()}

    def test_vigia_pide_un_respaldo_por_hora_entre_la_1_y_las_5(self):
        """Fable R3-5: una vez por hora de 01:00 a 04:59 UTC, siempre con respaldo=true (decide ci_intake_backup)."""
        with tempfile.TemporaryDirectory() as tmp:
            self.vigia_preparado(tmp)
            self.assertFalse(na.vigia_carga(ahora=self.ahora.replace(hour=0, minute=50)))   # antes: nada
            self.assertTrue(na.vigia_carga(ahora=self.ahora))
            self.assertFalse(na.vigia_carga(ahora=self.ahora + dt.timedelta(minutes=15)))   # misma hora
            self.assertTrue(na.vigia_carga(ahora=self.ahora + dt.timedelta(hours=1)))        # 04:00
            self.assertFalse(na.vigia_carga(ahora=self.ahora + dt.timedelta(hours=2)))       # 05:00: fuera
            self.assertEqual(self.hechos.count(('gh', 'workflow', 'run')), 2)

    def test_c3_ejecucion_de_hoy_sin_intake_no_calla_al_vigia(self):
        """C3: hoy hay una ejecución (un reloj que decidió «no cargar»): antes el vigía callaba; ahora pide el
        respaldo con respaldo=true y es ci_intake_backup.py quien decide (con una carga en verde, no carga)."""
        with tempfile.TemporaryDirectory() as tmp:
            self.vigia_preparado(tmp)
            na.ultima_ejecucion = lambda f: {**run(conclusion='success'), 'createdAt': self.ahora.isoformat()}
            ordenes = []
            sh = na.sh
            na.sh = lambda args, **kw: ordenes.append(list(args)) or sh(args, **kw)
            self.assertTrue(na.vigia_carga(ahora=self.ahora))
            lanzadas = [o for o in ordenes if o[:3] == ['gh', 'workflow', 'run']]
            self.assertEqual(len(lanzadas), 1, ordenes)
            lanzada = lanzadas[0]
            self.assertEqual(lanzada[-2:], ['-f', 'respaldo=true'])
            self.assertIn('main', lanzada)

    def test_pasada_y_vigia_comparten_la_marca(self):
        """Codex/CodeRabbit en #1339: la pasada tenía su propia marca y podía lanzar otra carga el mismo día."""
        with tempfile.TemporaryDirectory() as tmp:
            self.vigia_preparado(tmp)
            self.assertTrue(na.vigia_carga(ahora=self.ahora))
            # La API aún no lista la recién lanzada (la de ayer sigue siendo la última): la pasada no debe lanzar otra.
            na.pasada(solo=na.INGESTA, ahora=self.ahora + dt.timedelta(minutes=20))
            self.assertEqual(self.hechos.count(('gh', 'workflow', 'run')), 1)

    def test_servidor_listo_espera_el_puerto_y_detecta_la_caida(self):
        class Muerto:
            @staticmethod
            def poll():
                return 1
        self.assertFalse(na.servidor_listo(Muerto(), plazo=0.5))

    def test_workflow_ilegible_no_hay_pasos_pero_no_revienta(self):
        self.assertEqual(na.pasos_del_workflow(Path('.'), 'no-existe.yml', ['x']), [])

    def test_pyyaml_declarado_en_requirements(self):
        # 15/11: la CI no tenía PyYAML y un except lo tragaba; en local pasaba 62/62.
        req = (Path(__file__).resolve().parents[1] / 'scripts' / 'requirements.txt').read_text(encoding='utf-8')
        self.assertRegex(req, r'(?im)^pyyaml==')  # uv pip compile lo escribe en minúsculas

    def test_orden_segura(self):
        raiz = Path(__file__).resolve().parents[1]
        na.sh = self.originales['sh']   # git ls-files real: el repo de verdad
        py, node = sys.executable, na.exe('node')
        self.assertTrue(na.orden_segura([py, 'tests/test_night_autorepair.py'], raiz))
        self.assertTrue(na.orden_segura([py, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_x.py'], raiz))
        self.assertFalse(na.orden_segura([py, '-m', 'pip', 'install', 'x'], raiz))
        self.assertFalse(na.orden_segura([py, 'scripts/no-existe-nunca.py'], raiz))
        self.assertFalse(na.orden_segura([py, 'tests/../evil.py'], raiz))
        self.assertFalse(na.orden_segura([py, 'tests/test_night_autorepair.py', '$(rm)'], raiz))
        self.assertFalse(na.orden_segura(['bash', 'tests/test_night_autorepair.py'], raiz))
        self.assertFalse(na.orden_segura([node, '/etc/x.mjs'], raiz))

    def test_vigia_con_error_no_revienta_ni_marca(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.vigia_preparado(tmp)

            def falla(args, **kw):
                raise RuntimeError('gh caído')
            na.sh = falla
            self.assertFalse(na.vigia_carga(ahora=self.ahora))
            self.assertFalse((Path(tmp) / 'carga-lanzada.txt').exists())

    def test_comparacion_imposible_relanza(self):
        """CodeRabbit en #1339: sin poder comparar con main (API, SHA borrado) se relanza, no se bloquea."""
        na.ultima_ejecucion = lambda f: self.carga()

        na.codigo_nuevo_en_main = lambda sha: None   # git diff imposible (SHA borrado, sin red)
        na.pasada(solo=na.INGESTA)
        self.assertIn(('relanzar', na.INGESTA), self.hechos)

    def test_auto_merge_que_falla_queda_pendiente(self):
        """Codex en #1339: el merge diferido fallaba en silencio y se borraba `auto_pendiente`."""
        hoy = dt.datetime.now(dt.timezone.utc)
        self.estado['x.yml'] = {'relanzado': (hoy - dt.timedelta(hours=3)).isoformat(), 'auto_pendiente': True,
                                'pr': 7}
        na.ultima_ejecucion = lambda f: {**run(), 'createdAt': (hoy - dt.timedelta(hours=1)).isoformat()}
        na.gh_json = lambda *a: {'state': 'OPEN', 'createdAt': hoy.isoformat(), 'statusCheckRollup': []}

        def sh(args, **kw):
            self.hechos.append(tuple(args[:3]))
            if args[:3] == ['gh', 'pr', 'merge']:
                raise RuntimeError('gh pr merge → 1')
        na.sh = sh
        na.pasada(solo='x.yml')
        self.assertIn(('gh', 'pr', 'merge'), self.hechos)
        self.assertTrue(self.estado['x.yml'].get('auto_pendiente'))


class CodigoNuevoEnMainSinTope(unittest.TestCase):
    """Fable C2: la API de compare corta en 300 ficheros; tras una fusión de datos el código quedaba fuera."""

    def test_el_fichero_350_de_400_aparece(self):
        guardar = na.sh
        self.addCleanup(lambda: setattr(na, 'sh', guardar))
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(['git', *a], cwd=tmp, check=True, capture_output=True)
            git('init', '-q', '-b', 'main')
            git('config', 'user.email', 't@t'); git('config', 'user.name', 't')
            Path(tmp, 'a.txt').write_text('a')
            git('add', '.'); git('commit', '-qm', 'base')
            base = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=tmp, text=True).strip()
            Path(tmp, 'libros').mkdir(); Path(tmp, 'qa').mkdir()
            for i in range(400):
                destino = Path(tmp, 'qa', 'arreglo.mjs') if i == 349 else Path(tmp, 'libros', f'{i}.html')
                destino.write_text(str(i))
            git('add', '.'); git('commit', '-qm', 'datos')
            self.assertEqual(na.codigo_nuevo_en_main(base, base='main', repo=tmp), ['qa/arreglo.mjs'])
            self.assertEqual(na.codigo_nuevo_en_main(subprocess.check_output(
                ['git', 'rev-parse', 'HEAD'], cwd=tmp, text=True).strip(), base='main', repo=tmp), [])
            self.assertIsNone(na.codigo_nuevo_en_main('0' * 40, base='main', repo=tmp))


class ComparacionConMainRemoto(unittest.TestCase):
    def test_la_base_por_defecto_hace_fetch_de_main_y_del_sha(self):
        """05/12: al pasar a la referencia completa dejó de cumplirse startswith('origin/') y no se hacía fetch."""
        llamadas = []
        guardar = na.sh
        self.addCleanup(lambda: setattr(na, 'sh', guardar))
        na.sh = lambda args, **kw: llamadas.append(args) or type('R', (), {'stdout': '', 'returncode': 0})()
        na.codigo_nuevo_en_main('a' * 40)
        self.assertEqual(llamadas[:2], [['git', 'fetch', '-q', 'origin', '+refs/heads/main:refs/remotes/origin/main'],
                                        ['git', 'fetch', '-q', 'origin', 'a' * 40]])


class GhApiSinRepo(unittest.TestCase):
    def test_gh_api_no_lleva_repo_y_el_resto_si(self):
        """Codex en #1339: `gh api … --repo` → «unknown flag: --repo» en cada pasada."""
        llamadas = []
        guardar = na.sh
        self.addCleanup(lambda: setattr(na, 'sh', guardar))
        na.sh = lambda args, **kw: llamadas.append(args) or type('R', (), {'stdout': '{}'})()
        na.gh_json('api', 'repos/o/r/compare/a...main')
        na.gh_json('run', 'view', '1', '--json', 'jobs')
        self.assertNotIn('--repo', llamadas[0])
        self.assertIn('--repo', llamadas[1])


class PasosPorMetadatos(unittest.TestCase):
    """Codex en #1339: los pasos de navegador (`node qa/…`) no salían del registro y la puerta no los repetía."""

    WORKFLOW = '''
env:
  GLOBAL: si
jobs:
  qa:
    env:
      QA_ORIGIN: http://127.0.0.1:4173
      TOKEN: ${{ secrets.X }}
    steps:
      - uses: actions/checkout@v4
      - name: Navegador
        run: |
          python -m http.server 4173 &
          node qa/reading-intake-browser.mjs
      - name: Datos
        env:
          ESTRICTO: true
        run: >-
          python scripts/check-reading-data.py
          --strict
      - name: Tuberia
        run: python tests/x.py | tee salida.log
      - name: Bien
        run: node qa/otra.mjs
'''

    def setUp(self):
        guardar = {k: getattr(na, k) for k in ('gh_json', 'log')}
        self.addCleanup(lambda: [setattr(na, k, v) for k, v in guardar.items()])
        na.log = lambda m: None
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wt = Path(self.tmp.name)
        (self.wt / '.github/workflows').mkdir(parents=True)
        (self.wt / '.github/workflows/qa.yml').write_text(self.WORKFLOW, encoding='utf-8')
        pasos = [{'name': n, 'conclusion': c} for n, c in
                 (('Navegador', 'failure'), ('Datos', 'failure'), ('Tuberia', 'failure'), ('Bien', 'success'))]
        self.jobs = {'jobs': [{'name': 'qa', 'conclusion': 'failure', 'steps': pasos}]}

    def test_saca_las_ordenes_de_los_pasos_fallidos(self):
        vistos = []
        na.gh_json = lambda *a: vistos.append(a[2]) or self.jobs
        registro = 'Error: recommendations-x\nqa.yml failed (555)\n'
        pasos = na.pasos_de_las_ejecuciones(na.INGESTA, {'databaseId': 1}, registro, self.wt)
        self.assertEqual(vistos, ['1', '555'])
        self.assertEqual(pasos, ['GLOBAL=si QA_ORIGIN=http://127.0.0.1:4173 node qa/reading-intake-browser.mjs',
                                 'GLOBAL=si QA_ORIGIN=http://127.0.0.1:4173 ESTRICTO=true '
                                 + 'python scripts/check-reading-data.py --strict'])
        argv, env = na.preparar_orden(pasos[1])
        self.assertEqual(argv[1:], ['scripts/check-reading-data.py', '--strict'])
        self.assertEqual(env['ESTRICTO'], 'true')

    def test_sin_metadatos_vuelve_al_registro(self):
        def gh_json(*a):
            raise RuntimeError('API caída')
        na.gh_json = gh_json
        registro = "FAIL: test_a (test_modulo.Clase.test_a)"
        self.assertEqual(na.pasos_de_las_ejecuciones('qa.yml', {'databaseId': 1}, registro, self.wt),
                         ['python -m unittest discover -s tests -p test_modulo.py'])


class PuertaDirigida(unittest.TestCase):
    def test_repite_lo_que_fallo_y_las_pruebas_tocadas(self):
        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=wt, check=True)
            (wt / 'tests').mkdir()
            (wt / 'tests' / 'test-nuevo.py').write_text('raise SystemExit(1)\n')
            (wt / 'tests' / 'otro.py').write_text('')
            subprocess.run(['git', 'add', '-A'], cwd=wt, check=True)
            pasos = na.pasos_de_la_puerta(wt, '')
            self.assertEqual(pasos, ['python tests/test-nuevo.py'])
            guardar = na.guardar_puerta
            na.guardar_puerta = lambda w, t: None
            try:
                ok, texto = na.puerta_local(wt, '')
            finally:
                na.guardar_puerta = guardar
            self.assertFalse(ok)
            self.assertIn('tests/test-nuevo.py', texto)

    def test_prueba_unittest_tocada_se_descubre_entera(self):
        """Codex en #1339: ejecutar el módulo directo saltaba las clases definidas tras `unittest.main()`."""
        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=wt, check=True)
            (wt / 'tests').mkdir()
            (wt / 'tests' / 'test_cosa.py').write_text(
                'import unittest\nif __name__ == "__main__":\n    unittest.main()\n'
                'class Tarde(unittest.TestCase):\n    def test_x(self):\n        self.fail("vista")\n')
            subprocess.run(['git', 'add', '-A'], cwd=wt, check=True)
            self.assertEqual(na.pasos_de_la_puerta(wt, ''), ['python -m unittest discover -s tests -p test_cosa.py'])
            guardar = na.guardar_puerta
            na.guardar_puerta = lambda w, t: None
            try:
                ok, texto = na.puerta_local(wt, '', [])
            finally:
                na.guardar_puerta = guardar
            self.assertFalse(ok, texto)


class PlazoMataElArbol(unittest.TestCase):
    """15/11: un agente agotó su plazo y sus nietos (Lighthouse) siguieron vivos 10 h con las tuberías abiertas."""

    def test_el_nieto_muere_y_sh_vuelve(self):
        import os
        import time
        with tempfile.TemporaryDirectory() as tmp:
            pidf = Path(tmp) / 'nieto.pid'
            hijo = ('import subprocess,sys,time\n'
                    'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(600)"])\n'
                    f'open(r"{pidf}","w").write(str(p.pid))\n'
                    'time.sleep(600)\n')
            inicio = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):
                na.sh([sys.executable, '-c', hijo], cwd=tmp, timeout=5)
            self.assertLess(time.monotonic() - inicio, 60, 'sh se quedó esperando a las tuberías del nieto')
            nieto = int(pidf.read_text())
            time.sleep(1)
            if os.name == 'nt':
                vivo = str(nieto) in subprocess.run(['tasklist', '/FI', f'PID eq {nieto}', '/NH'], capture_output=True, check=False,
                                                    text=True).stdout
            else:
                try:
                    os.kill(nieto, 0)
                    vivo = True
                except OSError:
                    vivo = False
            self.assertFalse(vivo, 'el nieto sigue vivo tras el plazo')



class AutoMergeTrasLaReparacion(unittest.TestCase):
    """La reparación dura horas: si entretanto arrancó la carga, el auto-merge espera a una pasada sin ella."""
    def test_carga_que_arranca_durante_la_reparacion(self):
        originales = na.sh, na.ingesta_en_marcha
        llamadas = []

        def sh(args, **_):
            llamadas.append(args[:3])
            return subprocess.CompletedProcess(args, 0, 'https://github.com/o/r/pull/9', '')
        try:
            na.sh, na.ingesta_en_marcha = sh, lambda: True
            r = na.publicar_arreglo('x.yml', {'url': 'u'}, Path('.'), 'rama', 'codex', 'Titulo', '', auto=True)
            self.assertTrue(r.get('auto_pendiente'))
            self.assertNotIn(['gh', 'pr', 'merge'], llamadas)
            na.ingesta_en_marcha = lambda: False
            r = na.publicar_arreglo('x.yml', {'url': 'u'}, Path('.'), 'rama', 'codex', 'Titulo', '', auto=True)
            self.assertNotIn('auto_pendiente', r)
            self.assertIn(['gh', 'pr', 'merge'], llamadas)
        finally:
            na.sh, na.ingesta_en_marcha = originales


class PuertaSinPasosNoDiceVerde(unittest.TestCase):
    """Fable C4: con cero pasos ejecutados el cuerpo de la PR decía «en verde»."""

    def test_sin_pasos_no_dice_en_verde(self):
        with tempfile.TemporaryDirectory() as tmp:
            guardar = na.guardar_puerta
            na.guardar_puerta = lambda w, t: None
            try:
                ok, texto = na.puerta_local(Path(tmp), '', [])
            finally:
                na.guardar_puerta = guardar
        self.assertTrue(ok)
        linea = na.linea_comprobado(texto)
        self.assertNotIn('en verde', linea)
        self.assertIn('Sin verificación local', linea)

    def test_todo_omitido_no_dice_en_verde(self):
        self.assertNotIn('en verde', na.linea_comprobado('omitido: x\n0 ejecutados, 3 omitidos, 0 fallos'))
        self.assertIn('3 pasos omitidos', na.linea_comprobado('0 ejecutados, 3 omitidos, 0 fallos'))
        self.assertIn('2 pasos ejecutados en verde', na.linea_comprobado('ok a\nok b\n2 ejecutados, 1 omitidos, 0 fallos'))

    def test_el_cuerpo_de_la_pr_usa_la_puerta(self):
        cuerpos = []

        def sh(args, **kw):
            if args[:3] == ['gh', 'pr', 'create']:
                cuerpos.append(kw.get('entrada', ''))
            return subprocess.CompletedProcess(args, 0, 'https://github.com/o/r/pull/9', '')
        originales = na.sh, na.ingesta_en_marcha
        try:
            na.sh, na.ingesta_en_marcha = sh, lambda: False
            na.publicar_arreglo('x.yml', {'url': 'u'}, Path('.'), 'rama', 'codex', 'Titulo', '', auto=False,
                                puerta='0 ejecutados, 0 omitidos, 0 fallos')
        finally:
            na.sh, na.ingesta_en_marcha = originales
        self.assertNotIn('en verde', cuerpos[0])


class PatronDeWorktree(unittest.TestCase):
    """Fable C5: `…-123` no puede casar con `…-1234`."""

    def test_rutas_prefijo(self):
        import re
        patron = re.compile(na.patron_worktree(Path('C:/x/.worktrees/auto-123')), re.IGNORECASE)
        base = str(Path('C:/x/.worktrees/auto-123'))
        self.assertTrue(patron.search(rf'node {base}\qa\a.mjs'))
        self.assertTrue(patron.search(f'python -m http.server --directory "{base}"'))
        self.assertTrue(patron.search(f'git -C {base} status'))
        self.assertTrue(patron.search(f'cmd {base}'))
        self.assertTrue(patron.search(f'node {base.upper()}/qa/a.mjs'))
        self.assertFalse(patron.search(rf'node {base}4\qa\a.mjs'))
        self.assertFalse(patron.search(f'node {base}-b/qa/a.mjs'))


class EntornoVetado(unittest.TestCase):
    """Fable C6: variables que cambian qué código carga el intérprete no pasan a la puerta local."""

    def test_node_options_omite_la_orden(self):
        args, env = na.preparar_orden('NODE_OPTIONS=--require=x node qa/a.mjs')
        self.assertEqual((args, env), ([], {}))
        self.assertFalse(na.orden_segura(args, Path('.')))

    def test_vetadas(self):
        for paso in ('PYTHONPATH=x python tests/t.py', 'PATH=/tmp python tests/t.py', 'LD_PRELOAD=x.so node qa/a.mjs',
                     'path=x python tests/t.py', 'DYLD_INSERT_LIBRARIES=x node qa/a.mjs'):
            self.assertEqual(na.preparar_orden(paso)[0], [], paso)

    def test_las_demas_pasan(self):
        args, env = na.preparar_orden('READING_QA_BASE=http://127.0.0.1:4173 node qa/a.mjs')
        self.assertEqual(env, {'READING_QA_BASE': 'http://127.0.0.1:4173'})
        self.assertEqual(args[1:], ['qa/a.mjs'])

class IngestaEnMarchaTest(unittest.TestCase):
    def test_cada_estado_previo_a_terminar_cuenta_como_carga_en_marcha(self):
        """Una carga en `requested` (o cualquier estado anterior a completed) frena el auto-merge."""
        from unittest.mock import patch
        for estado in ('requested', 'pending', 'waiting', 'queued', 'in_progress'):
            with self.subTest(estado), patch.object(na, 'gh_json', lambda *a, e=estado: (
                    [{'status': e}] if a[a.index('--status') + 1] == e else [])):
                self.assertTrue(na.ingesta_en_marcha())
        with patch.object(na, 'gh_json', lambda *a: []):
            self.assertFalse(na.ingesta_en_marcha())


class DeshacerVaciaElIndice(unittest.TestCase):
    def test_fichero_en_stage_no_sobrevive(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                return subprocess.run(['git', *a], cwd=d, check=True, capture_output=True, text=True)

            g('init', '-q'); g('config', 'user.email', 't@t'); g('config', 'user.name', 't')
            (Path(d) / 'a.txt').write_text('a', encoding='utf-8'); g('add', '.'); g('commit', '-qm', 'a')
            (Path(d) / 'a.txt').write_text('cambio', encoding='utf-8')
            (Path(d) / 'AUTOREPAIR_NOFIX.md').write_text('x', encoding='utf-8'); g('add', 'AUTOREPAIR_NOFIX.md')
            (Path(d) / 'suelto.txt').write_text('x', encoding='utf-8')
            na.deshacer(Path(d))
            self.assertEqual(g('status', '--porcelain').stdout, '')


class EnsayosNoSonEstado(unittest.TestCase):
    """Un ensayo (dry_run, ASIN de prueba) en verde no tapa el fallo de la ejecución real anterior (05/12)."""

    def test_salta_los_ensayos(self):
        runs = [{'databaseId': 3, 'displayTitle': 'Ensayo sin publicar', 'conclusion': 'success'},
                {'databaseId': 2, 'displayTitle': 'Ensayo con ASIN de prueba', 'conclusion': 'success'},
                {'databaseId': 1, 'displayTitle': 'Reading catalogue intake', 'conclusion': 'failure'}]
        original = na.gh_listas.ultimas
        na.gh_listas.ultimas = lambda *a, n=1, **k: runs[:n]
        try:
            self.assertEqual(na.ultima_ejecucion('reading-catalogue-sync.yml')['databaseId'], 1)
            runs[:] = runs[:2]
            self.assertIsNone(na.ultima_ejecucion('reading-catalogue-sync.yml'))
        finally:
            na.gh_listas.ultimas = original

    def test_flujos_vigilados_con_modo_ensayo_lo_marcan_en_run_name(self):
        """Clase: todo flujo vigilado con entrada de ensayo debe titular esas ejecuciones «Ensayo…»."""
        import yaml
        raiz = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
        revisados = []
        for flujo in na.VIGILADOS:
            ruta = raiz / flujo
            if na.es_local(flujo) or not ruta.exists():
                continue
            datos = yaml.safe_load(ruta.read_text(encoding='utf-8'))
            disparo = datos.get('on', datos.get(True)) or {}
            entradas = ((disparo.get('workflow_dispatch') or {}) if isinstance(disparo, dict) else {}).get('inputs') or {}
            ensayo = [e for e in entradas if e in ('dry_run', 'test_asin') or 'ensayo' in e]
            if ensayo:
                revisados.append(flujo)
                with self.subTest(flujo):
                    run_name = str(datos.get('run-name', ''))
                    self.assertTrue(all(e in run_name for e in ensayo), run_name)
                    self.assertRegex(re.findall(r"'([^']*)'", run_name)[0], na.ENSAYO)
        self.assertIn('reading-catalogue-sync.yml', revisados)


# Diffs reales del 10/12: #2058 (autorreparación) repetía la línea de código de #2050 (otra sesión), con otro comentario.
DIFF_2058 = """diff --git a/tests/test-radar-drive-coverage.py b/tests/test-radar-drive-coverage.py
--- a/tests/test-radar-drive-coverage.py
+++ b/tests/test-radar-drive-coverage.py
@@ -26,7 +26,9 @@
-ics = radar.build_ics(items, clock)
+# El ICS se mide igual que el JSON público: con verified_at fijado al reloj de la revisión.
+ics = radar.build_ics(fresh, clock)
"""
DIFF_2050 = """diff --git a/config/lecciones.json b/config/lecciones.json
--- a/config/lecciones.json
+++ b/config/lecciones.json
@@ -144,6 +144,13 @@
+      "id": "cobertura-radar-reloj-fijo",
diff --git a/tests/test-radar-drive-coverage.py b/tests/test-radar-drive-coverage.py
--- a/tests/test-radar-drive-coverage.py
+++ b/tests/test-radar-drive-coverage.py
@@ -26,7 +26,9 @@
-ics = radar.build_ics(items, clock)
+# El calendario se mide igual: con el verified_at real, la reverificación sacaba fichas del ICS.
+ics = radar.build_ics(fresh, clock)
"""


class CandadoDuplicadas(unittest.TestCase):
    """Antes de abrir PR, la autorreparación mira si otra PR abierta ya trae el mismo arreglo (10/12: #2058 = #2050)."""

    def test_lineas_de_codigo_ignora_comentarios_y_borradas(self):
        self.assertEqual(na.lineas_de_codigo(DIFF_2058),
                         {'tests/test-radar-drive-coverage.py': {'ics = radar.build_ics(fresh, clock)'}})

    def test_caso_real_2058_es_duplicado_de_2050(self):
        self.assertTrue(na.es_duplicado(na.lineas_de_codigo(DIFF_2058), na.lineas_de_codigo(DIFF_2050)))

    def test_al_reves_no_lo_es_porque_toca_mas_ficheros(self):
        self.assertFalse(na.es_duplicado(na.lineas_de_codigo(DIFF_2050), na.lineas_de_codigo(DIFF_2058)))

    def test_mismo_fichero_con_otro_arreglo_no_es_duplicado(self):
        otro = DIFF_2050.replace('build_ics(fresh, clock)', 'build_ics(items, clock, normalizar=True)')
        self.assertFalse(na.es_duplicado(na.lineas_de_codigo(DIFF_2058), na.lineas_de_codigo(otro)))

    def test_solo_comentarios_nunca_es_duplicado(self):
        solo = DIFF_2058.replace('+ics = radar.build_ics(fresh, clock)\n', '')
        self.assertFalse(na.es_duplicado(na.lineas_de_codigo(solo), na.lineas_de_codigo(DIFF_2050)))

    def test_pr_que_ya_lo_arregla_consulta_solo_las_que_tocan_sus_ficheros(self):
        from unittest.mock import patch
        prs = [{'number': 2054, 'files': [{'path': 'scripts/site_shell.py'}]},
               {'number': 2050, 'files': [{'path': 'config/lecciones.json'},
                                          {'path': 'tests/test-radar-drive-coverage.py'}]}]
        pedidos = []

        def sh(args, **kw):
            pedidos.append(args[3])
            return subprocess.CompletedProcess(args, 0, DIFF_2050, '')
        with patch.object(na, 'gh_json', lambda *a: prs), patch.object(na, 'sh', sh):
            self.assertEqual(na.pr_que_ya_lo_arregla(DIFF_2058), 2050)
        self.assertEqual(pedidos, ['2050'])

    def test_si_gh_falla_publica(self):
        from unittest.mock import patch

        def roto(*a):
            raise RuntimeError('API caída')
        with patch.object(na, 'gh_json', roto), patch.object(na, 'log', lambda m: None):
            self.assertIsNone(na.pr_que_ya_lo_arregla(DIFF_2058))

    def test_registrar_duplicada_espera_a_la_otra_pr(self):
        e = {}
        na.registrar_intento(e, {'pr': 2050, 'agente': 'claude', 'titulo': 'ya lo arregla #2050', 'duplicada': True},
                             {'databaseId': 1, 'url': 'u'}, AHORA)
        self.assertEqual(e['pr'], 2050)
        self.assertFalse(e['pr_cerrada'])
        self.assertIn('#2050', e['historial'][-1]['resultado'])
        self.assertEqual(na.decidir(run(), e, AHORA, 1), 'esperar_pr')


if __name__ == '__main__':
    unittest.main()


class EstadoAislado(unittest.TestCase):
    def test_los_tests_nunca_escriben_en_el_estado_real(self):
        real = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'web-escritor-autorepair'
        self.assertNotEqual(na.ESTADO_DIR.resolve(), real.resolve())
        self.assertTrue(str(na.ESTADO_DIR).startswith(tempfile.gettempdir()))

    def test_todo_test_que_carga_el_estado_local_lo_aisla(self):
        for f in Path(__file__).parent.glob('test*.py'):
            texto = f.read_text(encoding='utf-8')
            # El uso real (cargar el script o el módulo), no la palabra: un nombre de test como
            # test_restaurar_borra_el_estado_local_… (catalogo_estado) no toca el estado del autorepair.
            if 'night-autorepair' in texto or re.search(r'\bimport estado_local\b|\bestado_local\.', texto):
                with self.subTest(f.name):
                    self.assertIn("os.environ['AUTOREPAIR_ESTADO_DIR']", texto)


class FetchConRefCompletaTest(unittest.TestCase):
    """MAIN_REF es refs/remotes/origin/main: el guard `startswith('origin/')` saltaba el fetch (Codex, #1845)."""

    def test_ref_completa_y_corta_traen_main_y_el_sha(self):
        for base in (na.MAIN_REF, 'origin/main'):
            llamadas = []
            original = na.sh
            na.sh = lambda args, **kw: llamadas.append(list(args)) or subprocess.CompletedProcess(args, 0, '', '')
            try:
                na.codigo_nuevo_en_main('abc1234', base=base, repo='.')
            finally:
                na.sh = original
            with self.subTest(base):
                fetches = [a for a in llamadas if a[:2] == ['git', 'fetch']]
                self.assertEqual(len(fetches), 2)
                self.assertIn('+refs/heads/main:refs/remotes/origin/main', fetches[0])
                self.assertIn('abc1234', fetches[1])
