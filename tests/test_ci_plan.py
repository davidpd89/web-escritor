"""Plan de CI por job (scripts/ci_plan.py): las suites de navegador se deciden antes de arrancar runners."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('ci_plan', ROOT / 'scripts/ci_plan.py')
ci_plan = importlib.util.module_from_spec(spec)
sys.modules['ci_plan'] = ci_plan
spec.loader.exec_module(ci_plan)


def plan(suite, files, lane='full', exists=lambda f: True):
    return ci_plan.plan(suite, 'pull_request', 'base', 'head', 'rama', files=files, lane=lane, exists=exists)


class Plan(unittest.TestCase):
    def test_fuera_de_una_pr_todo_completo(self):
        for event in ('push', 'schedule', 'workflow_dispatch', ''):
            r = ci_plan.plan('reflow', event, '', '', 'main')
            self.assertEqual((r['run'], r['shards'], r['detail_budget']), (True, list(range(4)), 1000), event)
        self.assertEqual(ci_plan.plan('pa11y', 'push', '', '', 'main')['shards'], [0, 1, 2, 3])

    def test_docs_y_scripts_no_arrancan_ninguna_suite(self):
        for suite in ('reflow', 'pa11y', 'lighthouse', 'visual'):
            r = plan(suite, ['docs/x.md', 'scripts/reading_algo.py', 'tests/test_x.py'])
            self.assertFalse(r['run'], suite)

    def test_herramientas_de_agentes_y_qa_python_no_arrancan_ninguna_suite(self):
        # Medido el 16/12: 4 de las últimas 30 PR de trabajadores solo tocaban esto y arrancaban reflow y contenidos.
        for files in (['config/lecciones/x.json'], ['qa/seo_tecnico_recorrido.py'], ['.claude/skills/x/SKILL.md'],
                      ['config/lecciones/x.json', 'qa/a.py', 'tests/test_a.py', 'docs/x.md']):
            for suite in ('reflow', 'pa11y', 'lighthouse', 'visual'):
                self.assertFalse(plan(suite, files)['run'], (suite, files))
            r = indices(files)
            self.assertEqual((r['grupos'], sorted(r['omitidos'])), (['general'], ['catalogo', 'paginas']), files)

    def test_config_que_alimenta_al_sitio_sigue_ejecutando(self):
        self.assertTrue(plan('reflow', ['config/reading-moods.json'])['run'])
        self.assertTrue(plan('reflow', ['config/lecciones/x.json', 'assets/styles.css'])['run'])
        self.assertIn('catalogo', indices(['config/reading-moods.json'])['grupos'])
        self.assertIn('catalogo', indices(['config/lecciones/x.json', 'data/content-registry.json'])['grupos'])

    def test_el_propio_plan_ejecuta_todo(self):
        for suite in ('reflow', 'pa11y', 'lighthouse', 'visual'):
            self.assertTrue(plan(suite, ['scripts/ci_plan.py'])['run'], suite)
            self.assertTrue(plan(suite, ['.github/workflows/ci-plan.yml'])['run'], suite)
            self.assertTrue(plan(suite, ['scripts/ci_plan.py'])['force'], suite)
            self.assertFalse(plan(suite, ['index.html'])['force'], suite)

    def test_via_de_contenido_un_shard_y_sin_lighthouse(self):
        files = ['recomendaciones/libros/a/index.html', 'data/reading-texts/a.json']
        self.assertEqual(plan('reflow', files, lane='content')['shards'], [0])
        self.assertEqual(plan('pa11y', files, lane='content')['shards'], [0])
        self.assertFalse(plan('lighthouse', files, lane='content')['run'])
        self.assertTrue(plan('visual', files, lane='content')['run'])

    def test_paginas_sueltas_un_shard_y_codigo_tres(self):
        self.assertEqual(plan('reflow', ['sobre-mi/index.html'])['shards'], [0])
        r = plan('reflow', ['assets/css/site.css'])
        self.assertEqual((r['run'], r['shards'], r['detail_budget']), (True, [0, 1, 2], 250))
        self.assertTrue(plan('reflow', ['scripts/build-reading-list.py'])['run'])

    def test_pagina_borrada_no_acota(self):
        r = plan('reflow', ['sobre-mi/index.html'], exists=lambda f: False)
        self.assertEqual(r['shards'], [0, 1, 2])

    def test_pa11y_paginas_sueltas_solo_esas_rutas(self):
        r = plan('pa11y', ['sobre-mi/index.html'])
        self.assertEqual((r['shards'], r['routes']), ([0], ['/', '/sobre-mi/']))
        for extra in ('assets/css/site.css', 'scripts/build-reading-list.py', '.pa11yci'):
            self.assertEqual(plan('pa11y', ['sobre-mi/index.html', extra])['routes'], [], extra)
        self.assertEqual(plan('pa11y', ['sobre-mi/index.html'], exists=lambda f: False)['routes'], [])
        self.assertEqual(plan('pa11y', ['sobre-mi/index.html'], lane='content')['routes'], [])

    def test_la_qa_pesada_no_corre_en_la_pr_segun_el_fichero_de_config(self):
        # ADR 0009: la lista sale de la base, no de la PR; sin lista legible, suite completa.
        solo = json.dumps({'pr': {'suites_ci_plan': ['visual', 'indices']}})
        for suite in ('pa11y', 'lighthouse', 'reflow'):
            r = ci_plan.plan(suite, 'pull_request', 'base', 'head', 'rama', files=['assets/css/site.css'],
                             lane='full', leer=lambda path: solo)
            self.assertEqual((r['run'], r['lane']), (False, 'postmerge'), suite)
        r = ci_plan.plan('visual', 'pull_request', 'base', 'head', 'rama', files=['assets/css/site.css'],
                         lane='full', leer=lambda path: solo)
        self.assertTrue(r['run'])
        r = ci_plan.plan('reflow', 'pull_request', 'base', 'head', 'rama', files=['assets/css/site.css'],
                         lane='full', leer=lambda path: 'no es json', exists=lambda f: True)
        self.assertTrue(r['run'])  # falla hacia lo seguro
        self.assertTrue(ci_plan.plan('reflow', 'push', '', '', 'main')['run'])  # main y la noche, siempre completo

    def test_lighthouse_y_visual_solo_sus_rutas_tocadas(self):
        todas = json.dumps({'pr': {'suites_ci_plan': ['lighthouse', 'visual']}})  # estas reglas valen cuando la suite corre
        leer = lambda path: todas if path == ci_plan.CHECKS_CONFIG else (ROOT / path).read_text(encoding='utf-8')  # noqa: E731

        def p(suite, files, **kw):
            return ci_plan.plan(suite, 'pull_request', 'base', 'head', 'rama', files=files, lane='full',
                                exists=kw.get('exists', lambda f: True), leer=leer)
        r = p('lighthouse', ['autor.html', 'sobre-mi/index.html'])
        self.assertEqual((r['run'], r['shards'], r['routes']), (True, [0], ['/autor.html']))
        r = p('visual', ['cuaderno/index.html', 'index.html'])
        self.assertEqual((r['run'], r['routes']), (True, ['/', '/cuaderno/']))
        for suite in ('lighthouse', 'visual'):
            r = p(suite, ['sobre-mi/index.html'])
            self.assertEqual((r['run'], r['routes']), (False, []), suite)  # la portada centinela no cuenta
            for extra in ('assets/css/site.css', 'scripts/build-reading-list.py'):
                r = p(suite, ['sobre-mi/index.html', extra])
                self.assertEqual((r['run'], r['routes']), (True, []), (suite, extra))
            r = p(suite, ['sobre-mi/index.html'], exists=lambda f: False)  # borrada: completa
            self.assertEqual((r['run'], r['routes']), (True, []), suite)
        # Sin poder leer la configuración de la base: suite completa.
        r = plan('lighthouse', ['autor.html'])
        self.assertEqual((r['run'], r['routes']), (True, []))

    def test_rutas_de_suite_se_leen_de_la_config_real(self):
        lh = ci_plan.suite_routes('lighthouse', (ROOT / 'lighthouserc.json').read_text(encoding='utf-8'))
        self.assertIn('/autor.html', lh)
        self.assertIn('/', lh)
        manifiesto = (ROOT / 'qa/visual-regression-routes.json').read_text(encoding='utf-8')
        vis = ci_plan.suite_routes('visual', manifiesto)
        self.assertEqual(vis, [r['route'] for r in json.loads(manifiesto)['routes']])
        self.assertIn('/cuaderno/', vis)

    def test_manifiesto_visual_raro_es_suite_completa(self):
        for malo in ('{', '{"routes": []}', '{"routes": [{"route": "/a/"}, {"route": "/a/"}]}',
                     '{"routes": [{"route": "a"}]}', '{"routes": [{"id": "x"}]}'):
            with self.subTest(malo):
                r = ci_plan.plan('visual', 'pull_request', 'base', 'head', 'rama', files=['cuaderno/index.html'],
                                 lane='full', exists=lambda f: True, leer=lambda _p, m=malo: m)
                self.assertEqual((r['run'], r['routes']), (True, []))

    def test_routes_por_env_y_no_interpoladas(self):
        wf = yaml.safe_load((ROOT / '.github/workflows/ci-plan.yml').read_text(encoding='utf-8'))
        self.assertIn('routes', wf[True]['workflow_call']['outputs'])
        self.assertIn('routes', wf['jobs']['plan']['outputs'])
        pa = (ROOT / '.github/workflows/pa11y-baseline.yml').read_text(encoding='utf-8')
        self.assertIn('PLAN_ROUTES: ${{ needs.plan.outputs.routes }}', pa)
        self.assertEqual(pa.count('needs.plan.outputs.routes'), pa.count('PLAN_ROUTES: ${{ needs.plan.outputs.routes }}'))
        for wf in ('lighthouse-ci', 'visual-regression-qa'):
            txt = (ROOT / f'.github/workflows/{wf}.yml').read_text(encoding='utf-8')
            self.assertIn('PLAN_ROUTES: ${{ needs.plan.outputs.routes }}', txt, wf)
            self.assertEqual(txt.count('needs.plan.outputs.routes'),
                             txt.count('PLAN_ROUTES: ${{ needs.plan.outputs.routes }}'), wf)

    def test_relevancia_por_suite_igual_que_los_pasos_changes(self):
        self.assertTrue(plan('lighthouse', ['manifest.json'])['run'])
        self.assertFalse(plan('pa11y', ['manifest.json'])['run'])
        self.assertTrue(plan('pa11y', ['.pa11yci'])['run'])
        self.assertTrue(plan('visual', ['qa/visual-baselines/x.png'])['run'])
        self.assertFalse(plan('lighthouse', ['qa/visual-baselines/x.png'])['run'])

    def test_dependencias_de_node_disparan_las_suites_de_navegador(self):
        """CI-007: package(-lock).json fija pa11y, Lighthouse y Playwright; cambiarlo cambia la medida."""
        for suite in ('pa11y', 'lighthouse', 'visual'):
            for fichero in ('package.json', 'package-lock.json'):
                with self.subTest(suite=suite, fichero=fichero):
                    self.assertTrue(plan(suite, [fichero])['run'])
        self.assertFalse(plan('pa11y', ['docs/package.json'])['run'])
        # Los paths de main viven en config/qa-main.json desde que main-qa lanza la QA tras desplegar (23/12).
        paths = json.loads((ROOT / 'config/qa-main.json').read_text(encoding='utf-8'))['workflows']['pa11y-baseline.yml']['paths']
        self.assertIn('package.json', paths)
        self.assertIn('package-lock.json', paths)

    def test_diff_imposible_es_suite_completa(self):
        import subprocess

        def falla(*a):
            raise subprocess.CalledProcessError(128, 'git')
        original = ci_plan.git
        ci_plan.git = falla
        try:
            r = ci_plan.plan('reflow', 'pull_request', 'base', 'head', 'rama')
        finally:
            ci_plan.git = original
        self.assertEqual((r['run'], r['shards']), (True, list(range(4))))

    def test_las_expresiones_coinciden_con_los_pasos_changes(self):
        # El paso `changes` sigue en cada workflow como segunda comprobación: si divergen, el plan arrancaría un
        # runner que luego no mide nada (o saltaría una suite que el paso habría ejecutado). Por eso el paso no lleva
        # su copia de la regex: scripts/ci_relevante.py la lee de ci_plan.RELEVANT por nombre de suite (#1885).
        for suite, wf in (('pa11y', 'pa11y-baseline'), ('lighthouse', 'lighthouse-ci'), ('visual', 'visual-regression-qa')):
            text = (ROOT / f'.github/workflows/{wf}.yml').read_text(encoding='utf-8')
            self.assertIn(f'.head.sha }}}}" {suite}\n', text, wf)
            self.assertNotIn(ci_plan.RELEVANT[suite].pattern, text, wf)

    def test_tocar_el_selector_de_los_workflows_audita_todo(self):
        r = plan('pa11y', ['scripts/ci_relevante.py'])
        self.assertTrue(r['run'] and r['force'])


def indices(files, event='pull_request'):
    # 23/12 (ADR 0009): indices ya no corre en la PR; estas reglas de grupos valen cuando la suite corre.
    con_indices = json.dumps({'pr': {'suites_ci_plan': ['indices']}})
    leer = lambda path: con_indices if path == ci_plan.CHECKS_CONFIG else (ROOT / path).read_text(encoding='utf-8')  # noqa: E731
    return ci_plan.plan('indices', event, 'base', 'head', 'rama', files=files, lane='full', leer=leer)


class Indices(unittest.TestCase):
    """content-index-check: cada grupo de la matriz solo corre si la PR cambia algo que lean sus chequeos."""

    def test_docs_tests_y_ci_solo_general(self):
        for files in (['docs/x.md'], ['tests/test_x.py', '.ci/informe.md'], ['README.md'],
                      ['.github/workflows/pa11y-baseline.yml'], ['scripts/fichero_que_nadie_usa_xyz.py']):
            r = indices(files)
            self.assertEqual((r['grupos'], sorted(r['omitidos'])), (['general'], ['catalogo', 'paginas']), files)

    def test_un_script_alcanzable_corre_su_grupo(self):
        self.assertIn('catalogo', indices(['scripts/build-reading-catalogue.py'])['grupos'])
        self.assertIn('paginas', indices(['scripts/check-copy-tildes.py'])['grupos'])

    def test_lo_publicado_y_el_propio_workflow_corren_todo(self):
        for f in ('index.html', 'data/content-registry.json', 'assets/css/site.css', 'scripts/brevo/x.py',
                  'scripts/requirements.txt', '.github/workflows/content-index-check.yml',
                  '.github/actions/materializar/action.yml'):
            r = indices([f])
            self.assertEqual((sorted(r['grupos']), r['omitidos']), (['catalogo', 'general', 'paginas'], []), f)

    def test_plan_tocado_o_fuera_de_pr_matriz_por_defecto(self):
        for r in (indices(['scripts/ci_plan.py']), indices(['docs/x.md'], event='push')):
            self.assertEqual((r['run'], r['grupos'], r['omitidos']), (True, [], []))

    def test_base_ilegible_matriz_por_defecto(self):
        def falla(path):
            raise OSError('sin base')
        r = ci_plan.plan('indices', 'pull_request', 'b', 'h', 'r', files=['docs/x.md'], lane='full', leer=falla)
        self.assertEqual((r['grupos'], r['omitidos']), ([], []))

    def test_alcanzables_sigue_menciones_con_guion_o_guion_bajo(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'build-a.py').write_text('"""No usa suelto.py."""\nimport b_mod  # ni comentado_x\n',
                                          encoding='utf-8')
            (p / 'b_mod.py').write_text("load('c-x.py')\n", encoding='utf-8')
            (p / 'c_x.py').write_text('', encoding='utf-8')
            (p / 'suelto.py').write_text('', encoding='utf-8')
            (p / 'comentado_x.py').write_text('', encoding='utf-8')
            (p / 'build-ab.py').write_text('', encoding='utf-8')
            (p / 'gen-1.py').write_text('', encoding='utf-8')
            yaml_txt = '# suelto.py no\nrun: python scripts/build-a.py --check'
            self.assertEqual(ci_plan.alcanzables([yaml_txt], p), {'build-a', 'b_mod', 'c_x'})
            # Un glob (clave de caché de materializar) alcanza todo lo que encaja.
            self.assertEqual(ci_plan.alcanzables(["hashFiles('scripts/gen-*.py')"], p), {'gen-1'})
            # Python roto: se lee entero, ante la duda relevante.
            (p / 'b_mod.py').write_text("def (:\n# suelto.py\n", encoding='utf-8')
            self.assertIn('suelto', ci_plan.alcanzables([yaml_txt], p))


class Workflows(unittest.TestCase):
    PESADOS = {'sitewide-reflow-qa': ['reflow-shard'], 'pa11y-baseline': ['pa11y-shard'],
               'lighthouse-ci': ['lighthouse'], 'visual-regression-qa': ['compare']}
    AGREGADORES = {'sitewide-reflow-qa': ('reflow-sitewide', 'reflow-shard'), 'pa11y-baseline': ('pa11y-baseline', 'pa11y-shard')}

    def jobs(self, wf):
        return yaml.safe_load((ROOT / f'.github/workflows/{wf}.yml').read_text(encoding='utf-8'))['jobs']

    def test_los_jobs_pesados_se_saltan_a_nivel_de_job_y_el_plan_caido_ejecuta(self):
        for wf, nombres in self.PESADOS.items():
            jobs = self.jobs(wf)
            self.assertEqual(jobs['plan'].get('uses'), './.github/workflows/ci-plan.yml', wf)
            for nombre in nombres:
                job = jobs[nombre]
                needs = job['needs'] if isinstance(job['needs'], list) else [job['needs']]
                self.assertIn('plan', needs, f'{wf}:{nombre}')
                # != 'false' (no == 'true'): si el plan falla, sus salidas quedan vacías y la suite corre completa.
                self.assertIn("needs.plan.outputs.run != 'false'", job['if'], f'{wf}:{nombre}')
                self.assertIn('!cancelled()', job['if'], f'{wf}:{nombre}')

    def test_force_del_plan_llega_a_los_selectores(self):
        # Codex #1724: si la PR solo cambia el plan, los pasos changes/sel no conocen esos ficheros y saltarían la
        # auditoría aunque el plan pida la suite completa.
        self.assertIn('value: ${{ jobs.plan.outputs.force }}',
                      (ROOT / '.github/workflows/ci-plan.yml').read_text(encoding='utf-8'))
        for wf, nombres in self.PESADOS.items():
            jobs = self.jobs(wf)
            for nombre in nombres:
                pasos = [s for s in jobs[nombre]['steps'] if s.get('id') in ('changes', 'sel')]
                self.assertTrue(pasos, f'{wf}:{nombre}')
                for paso in pasos:
                    texto = paso['run'] + str(paso.get('env', {}))
                    self.assertIn('needs.plan.outputs.force', texto, f'{wf}:{nombre}:{paso["id"]}')

    def test_la_matriz_tiene_valor_por_defecto_si_el_plan_no_responde(self):
        for wf, nombre in (('sitewide-reflow-qa', 'reflow-shard'), ('pa11y-baseline', 'pa11y-shard')):
            shard = self.jobs(wf)[nombre]['strategy']['matrix']['shard']
            self.assertRegex(shard, r"fromJSON\(needs\.plan\.outputs\.shards \|\| '\[0(, \d)+\]'\)", wf)

    def test_el_agregador_solo_acepta_saltado_si_el_plan_dijo_que_no(self):
        for wf, (agregador, shard) in self.AGREGADORES.items():
            job = self.jobs(wf)[agregador]
            self.assertEqual(set(job['needs']), {'plan', shard}, wf)
            run = job['steps'][-1]['run']
            self.assertIn('[ "$RESULT" = "skipped" ] && [ "$PLAN" = "success" ] && [ "$PLAN_RUN" = "false" ]', run, wf)

    def test_el_total_de_shards_sale_del_plan(self):
        text = (ROOT / '.github/workflows/sitewide-reflow-qa.yml').read_text(encoding='utf-8')
        self.assertIn("SHARD_TOTAL: ${{ needs.plan.outputs.total || '8' }}", text)
        self.assertNotIn("SHARD_TOTAL: '8'", text)
        self.assertIn('--shards ${{ needs.plan.outputs.total || 4 }}',
                      (ROOT / '.github/workflows/pa11y-baseline.yml').read_text(encoding='utf-8'))

    def test_el_plan_solo_descarga_scripts_y_usa_la_copia_de_la_base(self):
        plan_wf = yaml.safe_load((ROOT / '.github/workflows/ci-plan.yml').read_text(encoding='utf-8'))
        pasos = [p for p in plan_wf['jobs']['plan']['steps'] if p.get('id') != 'borrador']  # ADR 0008 F2
        checkout = pasos[0]['with']
        self.assertEqual((checkout['filter'], checkout['sparse-checkout'], checkout['fetch-depth']), ('blob:none', 'scripts', 0))
        self.assertIn('git archive "${BASE_SHA:-origin/main}" scripts', pasos[1]['run'])
        salidas = set(plan_wf[True]['workflow_call']['outputs'])  # yaml lee la clave `on` como True
        self.assertEqual(salidas, {'run', 'shards', 'total', 'lane', 'detail_budget', 'force', 'routes', 'grupos',
                                   'omitidos', 'borrador'})
        # La PR que estrena una suite se planifica con la base, que aún no la conoce (rc 2): suite completa, no rojo.
        self.assertIn('[ "$rc" -eq 2 ] || exit "$rc"', pasos[1]['run'])


if __name__ == '__main__':
    unittest.main()
