"""El refresco del radar abre la PR con la App, activa el auto-merge y termina sin esperar a la CI (17/12/2026).

Run 49832628725: el job ocupó un runner 3 h 09 min esperando la CI de su propia PR y dejó PR viejas sin fusionar
(#2397, #2408). Contrato: sin esperas, sin jobs nuevos, concurrencia que cancela, PR de días anteriores sustituidas."""
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/radar-clock-refresh.yml'
spec = importlib.util.spec_from_file_location('radar_abrir_pr', ROOT / 'scripts/radar_abrir_pr.py')
abrir = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abrir)


class PublicadorFalso:
    def __init__(self, env):
        self.env, self.llamadas = env, []

    def app_env(self):
        return self.env

    def gh(self, *args):
        self.llamadas.append(args)
        return 'https://github.com/o/r/pull/9'


class AbrirPrTest(unittest.TestCase):
    RAMA = 'automation/radar-clock-2026-12-17-1'

    def test_sin_app_falla_antes_de_empujar_nada(self):
        pub = PublicadorFalso(None)
        with mock.patch.object(abrir.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError):
                abrir.abrir(self.RAMA, '2026-12-17', publicador=pub)
        run.assert_not_called()
        self.assertEqual(pub.llamadas, [])

    def test_abre_la_pr_activa_auto_merge_con_el_token_de_la_app_y_termina(self):
        pub = PublicadorFalso({'GH_TOKEN': 'tok-app'})
        merges = []

        def run(cmd, **kw):
            merges.append((cmd, kw.get('env', {}).get('GH_TOKEN')))
            return subprocess.CompletedProcess(cmd, 0, '', '')
        with mock.patch.object(abrir.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as push:
            url = abrir.abrir(self.RAMA, '2026-12-17', publicador=pub, run=run, dormir=lambda s: self.fail('no espera'))
        self.assertTrue(push.call_args[0][0][-1] == self.RAMA and push.call_args[0][0][-2].endswith('push_rama.py'))
        self.assertEqual(url, 'https://github.com/o/r/pull/9')
        self.assertEqual(pub.llamadas[0][:2], ('pr', 'create'))
        self.assertEqual(merges, [(['gh', 'pr', 'merge', self.RAMA, '--auto', '--squash'], 'tok-app')])
        self.assertNotIn('--admin', merges[0][0])

    def test_reintenta_el_auto_merge_y_falla_si_no_se_activa(self):
        pub = PublicadorFalso({'GH_TOKEN': 't'})
        esperas = []
        run = mock.Mock(return_value=subprocess.CompletedProcess([], 1, '', 'Auto merge is not allowed'))
        with mock.patch.object(abrir.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)):
            with self.assertRaises(RuntimeError):
                abrir.abrir(self.RAMA, '2026-12-17', publicador=pub, run=run, dormir=esperas.append)
        self.assertEqual(run.call_count, abrir.INTENTOS_AUTOMERGE)
        self.assertEqual(len(esperas), abrir.INTENTOS_AUTOMERGE - 1)

    def test_solo_ramas_del_radar(self):
        with self.assertRaises(ValueError):
            abrir.abrir('main', '2026-12-17', publicador=PublicadorFalso({'GH_TOKEN': 't'}))


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.texto = WORKFLOW.read_text(encoding='utf-8')
        self.wf = yaml.safe_load(self.texto)

    def test_un_solo_job_sin_esperas_de_ci(self):
        self.assertEqual(list(self.wf['jobs']), ['refresh'])  # presupuesto_jobs igual: sin jobs nuevos
        for prohibido in ('publish-radar-refresh.py', 'gh run watch', 'gh pr checks', 'sleep ', 'PUBLICAR_HASTA',
                          'workflow run deploy-pages', '--admin'):
            self.assertNotIn(prohibido, self.texto)
        # 29/12: con 30 se cortaba construyendo el sitio en frío (run 52485264092).
        self.assertLessEqual(self.wf['jobs']['refresh']['timeout-minutes'], 50)

    def test_la_concurrencia_cancela_la_ejecucion_anterior(self):
        self.assertEqual(self.wf['concurrency'], {'group': 'refresh-radar-clock', 'cancel-in-progress': True})

    def test_el_paso_final_cierra_las_viejas_abre_con_la_app_y_acaba_ahi(self):
        pasos = self.wf['jobs']['refresh']['steps']
        ultimo = pasos[-1]
        self.assertEqual(ultimo['name'], 'Publish refresh branch and pull request')
        run = ultimo['run']
        self.assertLess(run.index('radar_pr_guard.py --supersede-stale'), run.index('git switch -c "$branch"'))
        self.assertTrue(run.rstrip().endswith('python scripts/radar_abrir_pr.py --branch "$branch" --today "$today"'))
        for var in ('REPARADOR_APP_ID', 'REPARADOR_APP_INSTALLATION_ID', 'REPARADOR_APP_PRIVATE_KEY'):
            self.assertIn(var, ultimo['env'])

    def test_permisos_minimos_sin_despachar_ni_estados(self):
        permisos = self.wf['permissions']
        self.assertNotIn('actions', permisos)
        self.assertNotIn('statuses', permisos)

    def test_el_script_activa_auto_merge_squash_sin_admin(self):
        fuente = (ROOT / 'scripts/radar_abrir_pr.py').read_text(encoding='utf-8')
        self.assertIn("'--auto', '--squash'", fuente)
        self.assertIsNone(re.search(r'--admin|time\.sleep\(\s*\d{3,}', fuente))


class LimpiezaDeExcepcionesTest(unittest.TestCase):
    """30/12 (run 52713981289): limpiar .lycheeignore construye toda la web y retocaba el atlas; la guarda lo tumbaba."""

    def test_solo_conserva_lychee_y_lo_que_ya_habia_cambiado_el_radar(self):
        pasos = yaml.safe_load(WORKFLOW.read_text(encoding='utf-8'))['jobs']['refresh']['steps']
        paso = next(p['run'] for p in pasos if '--prune-unused' in p.get('run', ''))
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            (repo / 'tests').mkdir(parents=True)
            ficheros = ['.lycheeignore', 'radar.html', 'atlas.html']
            for nombre in ficheros:
                (repo / nombre).write_text('antes\n', encoding='utf-8')
            (repo / 'tests/test-lychee-ignore-hygiene.py').write_text(
                "from pathlib import Path\n"
                "for n in ('.lycheeignore', 'atlas.html'):\n"
                "    Path(n).write_text('construido\\n', encoding='utf-8')\n", encoding='utf-8')
            git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'core.autocrlf=false']
            for orden in (['init', '-q'], ['add', '.'], ['commit', '-qm', 'base']):
                subprocess.run(git + orden, cwd=repo, check=True)
            (repo / 'radar.html').write_text('plazos de hoy\n', encoding='utf-8')
            subprocess.run([shutil.which('bash'), '-c', paso], cwd=repo, check=True,
                           env={**os.environ, 'RUNNER_TEMP': Path(tmp).as_posix()})
            leido = {n: (repo / n).read_text(encoding='utf-8').strip() for n in ficheros}
        self.assertEqual(leido, {'.lycheeignore': 'construido', 'radar.html': 'plazos de hoy', 'atlas.html': 'antes'})


if __name__ == '__main__':
    unittest.main()
