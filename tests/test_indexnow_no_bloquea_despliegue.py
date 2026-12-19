"""Caso 23 de la revisión GPT (25/11): la derivación de IndexNow reconstruye la web anterior antes de subir el artefacto
de Pages; si fallaba (BEFORE_SHA que no es ancestro, build antiguo roto, disco), no se desplegaba. Ahora se despliega
con la lista vacía y un aviso. Se ejecuta el bloque real del paso con un `python` simulado.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which('bash')


def paso():
    flujo = yaml.safe_load((ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8'))
    for job in flujo['jobs'].values():
        for step in job.get('steps', []):
            if step.get('name') == 'Derive changed public URLs for IndexNow':
                return step['run']
    raise AssertionError('falta el paso de IndexNow')


@unittest.skipUnless(BASH, 'sin bash')
class IndexNowNoBloqueaTest(unittest.TestCase):
    def correr(self, before):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo, bin_, temp = tmp / 'repo', tmp / 'bin', tmp / 'temp'
            for d in (repo, bin_, temp):
                d.mkdir()
            git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false']
            subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
            subprocess.run([*git, 'commit', '-q', '--allow-empty', '-m', 'x'], cwd=repo, check=True)
            stub = bin_ / 'python'
            stub.write_text('#!/bin/sh\nif [ "$2" = empty ]; then echo vacio > "$4"; exit 0; fi\nexit 3\n', encoding='utf-8')
            stub.chmod(0o755)
            env = {**os.environ, 'PATH': f'{bin_}{os.pathsep}{os.environ["PATH"]}', 'RUNNER_TEMP': str(temp),
                   'BEFORE_SHA': before}
            hecho = subprocess.run([BASH, '-c', paso()], cwd=repo, env=env, capture_output=True, text=True)
            salida = (temp / 'indexnow-urls.json').read_text().strip() if (temp / 'indexnow-urls.json').exists() else None
            return hecho.returncode, salida, hecho.stdout + hecho.stderr

    def test_sha_que_no_es_ancestro_despliega_sin_indexnow(self):
        rc, salida, log = self.correr('ab' * 20)
        self.assertEqual(rc, 0, log)
        self.assertEqual(salida, 'vacio')
        self.assertIn('IndexNow sin derivar', log)

    def test_sin_before_sigue_igual(self):
        self.assertEqual(self.correr('')[:2], (0, 'vacio'))


class IndexNowFueraDelDespliegueTest(unittest.TestCase):
    """CI-034: el aviso no comparte run (ni grupo de concurrencia) con el despliegue."""

    def setUp(self):
        self.despliegue = yaml.safe_load((ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8'))
        self.aviso = yaml.safe_load((ROOT / '.github/workflows/indexnow-after-deploy.yml').read_text(encoding='utf-8'))
        self.job = self.aviso['jobs']['notify']
        self.pasos = {s['name']: s for s in self.job['steps']}

    def test_ningun_job_del_despliegue_envia_a_indexnow(self):
        for nombre, job in self.despliegue['jobs'].items():
            for step in job.get('steps', []):
                self.assertNotIn('indexnow.py submit', step.get('run', ''), nombre)

    def test_se_dispara_al_acabar_el_despliegue_de_main(self):
        on = self.aviso[True] if True in self.aviso else self.aviso['on']   # YAML 1.1: «on» es True
        self.assertEqual(on['workflow_run']['workflows'], [self.despliegue['name']])
        self.assertEqual(on['workflow_run']['types'], ['completed'])
        self.assertEqual(on['workflow_run']['branches'], ['main'])
        # 18/12: el despliegue no lleva candado de workflow; si lo llevara, el job `indexnow` (después de publicar)
        # retendría el despliegue siguiente 9-15 min. El candado va en `build` y `deploy`.
        self.assertNotIn('concurrency', self.despliegue)
        self.assertNotIn('concurrency', self.despliegue['jobs']['indexnow'])
        self.assertFalse(self.aviso['concurrency']['cancel-in-progress'])
        self.assertEqual(self.aviso['permissions'], {'actions': 'read', 'contents': 'read'})
        self.assertIn("workflow_run.conclusion == 'success'", self.job['if'])

    def test_ejecuta_codigo_de_main_y_solo_datos_del_run_padre(self):
        """Sonar (#1897): workflow_run no ejecuta código del head_sha del padre, que podría venir de un fork."""
        checkout = self.pasos['Checkout trusted main']['with']
        self.assertNotIn('ref', checkout)
        self.assertFalse(checkout['persist-credentials'])
        self.assertNotIn('head_sha', (ROOT / '.github/workflows/indexnow-after-deploy.yml').read_text(encoding='utf-8'))
        for condicion in ('head_repository.full_name == github.repository', "event != 'pull_request'"):
            self.assertIn(condicion, self.job['if'])
        bajada = self.pasos['Download IndexNow change set']['with']
        self.assertEqual(bajada['run-id'], '${{ github.event.workflow_run.id }}')
        subida = [s for j in self.despliegue['jobs'].values() for s in j.get('steps', [])
                  if s.get('name') == 'Upload IndexNow change set']
        self.assertEqual(subida[0]['with']['name'], bajada['name'])

    def test_el_job_de_despliegue_que_consulta_existe(self):
        self.assertIn('deploy', self.despliegue['jobs'])
        self.assertIn('select(.name == "deploy")', self.pasos['Did the parent run publish?']['run'])
        for nombre, paso in self.pasos.items():
            if nombre != 'Did the parent run publish?':
                self.assertEqual(paso.get('if'), "steps.padre.outputs.publicado == 'true'", nombre)

    def test_sin_despliegue_no_aplica_y_no_falla(self):
        """Cambio de día descartado: success sin deploy ni artefacto → publicado=false, rc 0."""
        if not BASH:
            self.skipTest('sin bash')
        for deploy, artefacto, esperado in (('', '', 'false'), ('skipped', '', 'false'), ('success', '', 'false'),
                                            ('success', '123', 'true')):
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                bin_ = tmp / 'bin'
                bin_.mkdir()
                (bin_ / 'gh').write_text('#!/bin/sh\ncase "$2" in */jobs) echo "%s";; *) echo "%s";; esac\n'
                                         % (deploy, artefacto), encoding='utf-8')
                (bin_ / 'gh').chmod(0o755)
                salida = tmp / 'out'
                env = {**os.environ, 'PATH': f'{bin_}{os.pathsep}{os.environ["PATH"]}', 'GITHUB_OUTPUT': str(salida),
                       'RUN_ID': '1', 'REPO': 'o/r', 'GH_TOKEN': 'x'}
                hecho = subprocess.run([BASH, '-c', self.pasos['Did the parent run publish?']['run']], env=env,
                                       capture_output=True, text=True)
                self.assertEqual(hecho.returncode, 0, hecho.stderr)
                self.assertEqual(salida.read_text().strip(), f'publicado={esperado}', (deploy, artefacto))


if __name__ == '__main__':
    unittest.main()
