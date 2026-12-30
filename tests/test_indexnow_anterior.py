"""scripts/indexnow_anterior.py: IndexNow compara con el último despliegue en verde en vez de reconstruir (23/12/2026).

Clase de fallo: elegir un «antes» que no es lo publicado (run en rojo, de otra rama, posterior o que no es ancestro) o
bloquear el despliegue cuando no hay artefacto. Sin él, el paso reconstruye como antes.
"""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('indexnow_anterior', ROOT / 'scripts' / 'indexnow_anterior.py')
ia = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ia)

VIVOS = [{'name': 'sitio-publicado'}, {'name': 'indexnow-registro-despues'}, {'name': 'presupuesto-sitio'}]


def run(rid, sha='a' * 40, conclusion='success'):
    return {'id': rid, 'head_sha': sha, 'conclusion': conclusion}


class Elegir(unittest.TestCase):
    def test_el_mas_reciente_en_verde_y_anterior(self):
        runs = [run(30), run(20, 'b' * 40), run(10)]
        self.assertEqual(ia.elegir(runs, 25, lambda _: VIVOS, lambda _: True)['id'], 20)

    def test_salta_el_actual_y_los_que_no_son_ancestro(self):
        runs = [run(25), run(20, 'c' * 40), run(10, 'd' * 40)]
        elegido = ia.elegir(runs, 25, lambda _: VIVOS, lambda sha: sha == 'd' * 40)
        self.assertEqual(elegido['id'], 10)

    def test_sin_artefactos_vivos_reconstruye(self):
        caducado = [{'name': 'sitio-publicado', 'expired': True}, {'name': 'indexnow-registro-despues'}]
        self.assertIsNone(ia.elegir([run(20), run(10)], 25, lambda _: caducado, lambda _: True))
        self.assertIsNone(ia.elegir([run(20)], 25, lambda _: [{'name': 'sitio-publicado'}], lambda _: True))

    def test_rojo_no_vale(self):
        self.assertIsNone(ia.elegir([run(20, conclusion='failure')], 25, lambda _: VIVOS, lambda _: True))

    def test_api_caida_no_bloquea(self):
        with tempfile.TemporaryDirectory() as tmp:
            salida = Path(tmp) / 'out'
            env = {'GITHUB_REPOSITORY': 'o/r', 'GITHUB_RUN_ID': '25', 'GITHUB_OUTPUT': str(salida)}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(ia, 'gh_api', side_effect=ia.subprocess.CalledProcessError(1, 'gh')):
                ia.main()
            self.assertIn('hay=false', salida.read_text(encoding='utf-8'))


class Workflow(unittest.TestCase):
    def setUp(self):
        flujo = yaml.safe_load((ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8'))
        self.job = flujo['jobs']['indexnow']
        self.pasos = {s.get('name'): s for s in self.job['steps']}

    def test_solo_en_push_y_antes_de_derivar(self):
        nombres = [s.get('name') for s in self.job['steps']]
        anterior = self.pasos['Web anterior desde el último despliegue']
        # push (histórico) o despacho de despliegue-pendiente.yml con el SHA del último despliegue en verde (26/12).
        self.assertEqual(anterior['if'], "github.event_name == 'push' || inputs.before_sha != ''")
        self.assertIn('dia', self.job['needs'])
        self.assertLess(nombres.index('Web anterior desde el último despliegue'),
                        nombres.index('Derive changed public URLs for IndexNow'))
        self.assertEqual(self.job['permissions'].get('actions'), 'read', 'gh run download necesita actions: read')

    def test_derivar_reconstruye_si_el_artefacto_no_sirve(self):
        paso = self.pasos['Derive changed public URLs for IndexNow']
        self.assertIn('steps.anterior.outputs.hay', paso['env']['ANTERIOR_HAY'])
        self.assertIn('steps.anterior.outputs.dir', paso['env']['ANTERIOR_DIR'])
        texto = paso['run']
        self.assertLess(texto.index('$ANTERIOR_DIR/dist'), texto.index('git worktree add'),
                        'primero el artefacto; la reconstrucción queda de respaldo')

    def test_el_sitio_viaja_comprimido_y_pages_solo_si_es_principal(self):
        flujo = yaml.safe_load((ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8'))
        pasos = [(job, paso) for job, datos in flujo['jobs'].items() for paso in datos.get('steps', [])]
        subidas = [p for _, p in pasos if p.get('with', {}).get('name') == 'sitio-publicado'
                   and p['uses'].startswith('actions/upload-artifact@')]
        self.assertEqual(len(subidas), 1)
        bajadas = [job for job, p in pasos if p.get('with', {}).get('name') == 'sitio-publicado'
                   and p['uses'].startswith('actions/download-artifact@')]
        self.assertEqual(bajadas, ['indexnow', 'deploy'])
        for _, paso in pasos:
            if 'pages' in str(paso.get('uses', '')):
                self.assertIn("primario != 'true'", paso.get('if', ''), paso.get('name'))


if __name__ == '__main__':
    unittest.main()
