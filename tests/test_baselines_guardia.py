"""Contrato del detector de baselines visuales en la PR (23/12/2026, #2774 → #2790).

#2774 cambió el CSS de todo el sitio sin recapturar qa/visual-baselines/ y Visual regression quedó rojo en main. El
detector (scripts/ci_plan.py) dice qué ficheros de la PR cambian lo que pintan las rutas medidas sin recaptura
posterior; la guardia (scripts/baselines_guardia.py) bloquea el check obligatorio «Marcadores de salto de CI» y el job
«Recapturar baselines» sube los PNG con identidad bot. Umbral y comparación no cambian.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('ci_plan', ROOT / 'scripts/ci_plan.py')
ci_plan = importlib.util.module_from_spec(spec)
sys.modules['ci_plan'] = ci_plan
spec.loader.exec_module(ci_plan)
spec_g = importlib.util.spec_from_file_location('baselines_guardia', ROOT / 'scripts/baselines_guardia.py')
guardia = importlib.util.module_from_spec(spec_g)
spec_g.loader.exec_module(guardia)

MEDIDOS = {'assets/v1-shell.css', 'assets/v1-tokens.css', 'assets/v1-home.css', 'script.js'}
PNG = 'qa/visual-baselines/home__mobile.png'
TRAILER_MSG = f'Baselines visuales recapturadas\n\n{ci_plan.TRAILER_RECAPTURA}\n'


def commits(*listas):
    return [(f'c{i}', files, msg) for i, (files, msg) in enumerate(listas)]


class Detector(unittest.TestCase):
    def test_css_global_sin_recaptura_bloquea(self):
        # El caso de #2774: tokens y shell cambiados, ningún PNG.
        r = ci_plan.baselines_pendientes(commits((['assets/v1-tokens.css', 'assets/v1-shell.css'], 'azul')), MEDIDOS)
        self.assertEqual(r, ['assets/v1-tokens.css', 'assets/v1-shell.css'])

    def test_hoja_de_una_sola_ruta_medida_tambien_cuenta(self):
        self.assertEqual(ci_plan.baselines_pendientes(commits((['assets/v1-home.css'], 'x')), MEDIDOS),
                         ['assets/v1-home.css'])

    def test_plantilla_comun_cuenta_siempre(self):
        for medidos in (MEDIDOS, None, set()):
            self.assertEqual(ci_plan.baselines_pendientes(commits((['scripts/site_shell.py'], 'x')), medidos),
                             ['scripts/site_shell.py'], medidos)

    def test_lo_que_no_pintan_las_rutas_medidas_no_bloquea(self):
        files = ['assets/catalogo.css', 'docs/x.md', 'scripts/reading_algo.py', 'tests/test_x.py', '.ci/x.md',
                 'lecturas/a/index.html']
        self.assertEqual(ci_plan.baselines_pendientes(commits((files, 'x')), MEDIDOS), [])

    def test_recaptura_posterior_pone_a_cero(self):
        r = ci_plan.baselines_pendientes(commits((['assets/v1-shell.css'], 'css'), ([PNG], 'baselines')), MEDIDOS)
        self.assertEqual(r, [])

    def test_recaptura_en_el_mismo_commit_vale(self):
        self.assertEqual(ci_plan.baselines_pendientes(commits((['assets/v1-shell.css', PNG], 'todo')), MEDIDOS), [])

    def test_css_despues_de_la_recaptura_la_vuelve_a_pedir(self):
        r = ci_plan.baselines_pendientes(
            commits((['assets/v1-shell.css'], 'a'), ([PNG], 'b'), (['assets/v1-home.css'], 'c')), MEDIDOS)
        self.assertEqual(r, ['assets/v1-home.css'])

    def test_commit_vacio_del_bot_con_trailer_es_recaptura(self):
        # CSS que no cambia ningún píxel: el bot commitea vacío con el trailer y la guardia no vuelve a pedirla.
        r = ci_plan.baselines_pendientes(commits((['assets/v1-shell.css'], 'css'), ([], TRAILER_MSG)), MEDIDOS)
        self.assertEqual(r, [])

    def test_solo_png_cuenta_como_recaptura(self):
        r = ci_plan.baselines_pendientes(
            commits((['assets/v1-shell.css'], 'css'), (['qa/visual-baselines/LEEME.md'], 'nota')), MEDIDOS)
        self.assertEqual(r, ['assets/v1-shell.css'])

    def test_respaldo_sin_manifiesto_legible(self):
        for path in ('styles.css', 'script.js', 'assets/v1-shell.css', 'assets/v1-nuevo.js'):
            self.assertTrue(ci_plan.afecta_baselines(path, None), path)
        for path in ('assets/catalogo.css', 'assets/v1/x.css', 'docs/styles.css'):
            self.assertFalse(ci_plan.afecta_baselines(path, None), path)

    def test_ruta_a_html(self):
        self.assertEqual([ci_plan.ruta_a_html(r) for r in ('/', '/cuaderno/', '/libros/samuel-entre-mundos/',
                                                            '/aviso-legal')],
                         ['index.html', 'cuaderno/index.html', 'libros/samuel-entre-mundos/index.html',
                          'aviso-legal.html'])


class AssetsMedidos(unittest.TestCase):
    MANIFIESTO = json.dumps({'routes': [{'id': 'home', 'route': '/'}, {'id': 'reco', 'route': '/reco/'}]})

    def test_lee_href_y_src_locales_con_y_sin_version(self):
        paginas = {
            ci_plan.VISUAL_MANIFEST: self.MANIFIESTO,
            'index.html': '<link rel="stylesheet" href="/assets/v1-shell.css?v=3"><script src=\'/script.js\'></script>'
                          '<link href="https://fonts.example/x.css"><img src="/assets/a.png">',
        }

        def leer(path):
            if path not in paginas:
                raise OSError(path)   # /reco/ sin HTML versionado (hoy /recomendaciones/): se salta
            return paginas[path]
        self.assertEqual(ci_plan.assets_medidos(leer), {'assets/v1-shell.css', 'script.js'})

    def test_manifiesto_ilegible_da_respaldo(self):
        def leer(path):
            raise subprocess.CalledProcessError(128, 'git show')
        self.assertIsNone(ci_plan.assets_medidos(leer))
        self.assertIsNone(ci_plan.assets_medidos(lambda p: '{"routes": []}'))

    def test_sitio_real_incluye_las_hojas_globales(self):
        # Contrato con el sitio: si las páginas medidas dejaran de enlazar el shell, el detector se quedaría ciego.
        medidos = ci_plan.assets_medidos(lambda p: (ROOT / p).read_text(encoding='utf-8'))
        self.assertIsNotNone(medidos)
        self.assertTrue({'assets/v1-shell.css', 'assets/v1-tokens.css', 'assets/v1-base.css'} <= medidos, medidos)


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class GuardiaConGit(unittest.TestCase):
    """De punta a punta sobre un repo de verdad: rev-list, diff-tree -z, mensajes y git show de la cabeza."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'user.email', 't@example.invalid')
        git(self.repo, 'config', 'user.name', 't')
        self.escribir(ci_plan.VISUAL_MANIFEST, json.dumps({'routes': [{'id': 'home', 'route': '/'}]}))
        self.escribir('index.html', '<link href="/assets/v1-shell.css">')
        self.escribir('assets/v1-shell.css', 'a{}')
        self.escribir('assets/otra hoja.css', 'b{}')
        self.base = self.commit('base')
        self.addCleanup(self.tmp.cleanup)

    def escribir(self, path, texto):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(texto, encoding='utf-8')

    def commit(self, msg, *, vacio=False):
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', *(['--allow-empty'] if vacio else []), '-m', msg)
        return git(self.repo, 'rev-parse', 'HEAD')

    def veredicto(self):
        with mock.patch.object(ci_plan, 'ROOT', self.repo):
            return guardia.veredicto(self.base, git(self.repo, 'rev-parse', 'HEAD'))

    def test_css_medido_bloquea_y_la_recaptura_del_bot_desbloquea(self):
        self.escribir('assets/v1-shell.css', 'a{color:blue}')
        self.escribir('assets/otra hoja.css', 'b{color:red}')   # no la enlaza ninguna ruta medida
        self.commit('un solo azul')
        self.assertEqual(self.veredicto(), ['assets/v1-shell.css'])
        self.commit(TRAILER_MSG, vacio=True)
        self.assertEqual(self.veredicto(), [])

    def test_png_commiteado_a_mano_desbloquea(self):
        self.escribir('assets/v1-shell.css', 'a{color:blue}')
        self.commit('css')
        self.escribir(PNG, 'png')
        self.commit('baselines')
        self.assertEqual(self.veredicto(), [])

    def test_main_salida_y_mensaje(self):
        self.escribir('assets/v1-shell.css', 'a{color:blue}')
        head = self.commit('css')
        out = Path(self.tmp.name) / 'out.txt'
        env = {'BASE_SHA': self.base, 'HEAD_SHA': head, 'GITHUB_OUTPUT': str(out)}
        with mock.patch.object(ci_plan, 'ROOT', self.repo), mock.patch.dict(os.environ, env), \
                mock.patch('sys.stdout') as stdout:
            self.assertEqual(guardia.main(), 0)   # bloquea el paso siguiente, no este
        impreso = ''.join(c.args[0] for c in stdout.write.call_args_list)
        self.assertIn('assets/v1-shell.css', impreso)
        self.assertIn('capture_baseline=true', impreso)
        self.assertEqual(out.read_text(encoding='utf-8'), 'pendientes=true\n')

    def test_git_roto_bloquea_por_si_acaso(self):
        out = Path(self.tmp.name) / 'out.txt'
        env = {'BASE_SHA': 'no-existe', 'HEAD_SHA': 'tampoco', 'GITHUB_OUTPUT': str(out)}
        with mock.patch.object(ci_plan, 'ROOT', self.repo), mock.patch.dict(os.environ, env), \
                mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            self.assertEqual(guardia.main(), 0)
        self.assertEqual(out.read_text(encoding='utf-8'), 'pendientes=true\n')


class Workflow(unittest.TestCase):
    def setUp(self):
        self.wf = yaml.safe_load((ROOT / '.github/workflows/pr-marcadores.yml').read_text(encoding='utf-8'))

    def test_la_guardia_corre_en_el_check_obligatorio_y_bloquea(self):
        job = self.wf['jobs']['marcadores']
        self.assertEqual(job['name'], 'Marcadores de salto de CI')
        pasos = {p.get('id'): p for p in job['steps']}
        self.assertIn('scripts/baselines_guardia.py', pasos['baselines']['run'])
        self.assertEqual(job['outputs']['baselines'], '${{ steps.baselines.outputs.pendientes }}')
        bloqueo = [p for p in job['steps'] if 'steps.baselines.outputs.pendientes' in str(p.get('if', ''))
                   and 'exit 1' in str(p.get('run', ''))]
        self.assertEqual(len(bloqueo), 1)
        self.assertIn('exit 1', bloqueo[0]['run'])

    def test_el_check_despacha_la_recaptura_sin_codigo_de_la_pr_ni_job_aparte(self):
        # Un job más pasaba el presupuesto de jobs de la PR (ADR 0009): el lanzamiento es un paso del job obligatorio,
        # que por eso corre los scripts de main y lee la PR solo con git.
        self.assertEqual(set(self.wf['jobs']), {'marcadores'})
        job = self.wf['jobs']['marcadores']
        self.assertEqual(job['permissions']['actions'], 'write')
        checkout = job['steps'][0]
        self.assertIn('actions/checkout', checkout['uses'])
        self.assertIn('github.event.pull_request.base.sha', checkout['with']['ref'])
        self.assertNotIn('head', checkout['with']['ref'])
        self.assertIs(checkout['with']['persist-credentials'], False)
        pasos = [p for p in job['steps'] if 'gh workflow run baselines-pr.yml' in str(p.get('run', ''))]
        self.assertEqual(len(pasos), 1)
        self.assertIn('gh workflow run baselines-pr.yml --ref main', pasos[0]['run'])
        for trozo in ("steps.baselines.outputs.pendientes == 'true'", "github.event.action != 'edited'",
                      'github.event.pull_request.head.repo.full_name == github.repository'):
            self.assertIn(trozo, pasos[0]['if'])
        self.assertEqual([p for p in job['steps'] if 'uses' in p], [checkout])
        self.assertNotIn('secrets.', yaml.safe_dump(self.wf))

    def test_recaptura_en_ci_con_la_app_y_el_trailer(self):
        wf = yaml.safe_load((ROOT / '.github/workflows/baselines-pr.yml').read_text(encoding='utf-8'))
        self.assertEqual(set(wf[True]), {'workflow_dispatch'})   # fuera de pull_request (R5-8)
        job = wf['jobs']['recapturar']
        self.assertEqual(job['runs-on'], 'ubuntu-24.04')   # el runner que compara en main
        runs = '\n'.join(p.get('run', '') for p in job['steps'])
        self.assertIn('node qa/visual-regression-browser.mjs --update-baseline', runs)
        self.assertIn(ci_plan.TRAILER_RECAPTURA, runs)
        self.assertIn('--allow-empty', runs)
        self.assertIn('git add -A -- qa/visual-baselines/', runs)   # solo los PNG
        self.assertIn('git show FETCH_HEAD:scripts/app_token.mjs', runs)   # token con el script de main
        self.assertIn('--force-with-lease="$RAMA:$SHA"', runs)
        self.assertIn('isCrossRepository', runs)

if __name__ == '__main__':
    unittest.main()
