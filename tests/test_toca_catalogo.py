"""Modo del humo del catálogo en la puerta obligatoria (scripts/toca_catalogo.py) y su cableado en el agregador."""
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('toca_catalogo', ROOT / 'scripts' / 'toca_catalogo.py')
toca = importlib.util.module_from_spec(spec)
spec.loader.exec_module(toca)


class Modo(unittest.TestCase):
    def test_ajeno_al_catalogo_es_none(self):
        self.assertEqual(toca.modo(['README.md', 'scripts/reading-texts.py']), 'none')

    def test_css_global_es_full(self):
        self.assertEqual(toca.modo(['assets/css/main.css']), 'full')

    def test_lote_de_datos_es_data(self):
        self.assertEqual(toca.modo(['data/reading-catalogue/libros/a.json', 'data/reading-catalogue.json',
                                    'assets/reading-catalogue.json', 'mapa-del-sitio/index.html']), 'data')

    def test_datos_y_codigo_es_full(self):
        self.assertEqual(toca.modo(['data/reading-catalogue.json', 'assets/reading-catalogue.js']), 'full')

    def test_plantilla_builder_y_qa_son_full(self):
        for ruta in ('scripts/templates/reading-catalogue.html.tmpl', 'scripts/build-reading-catalogue.py',
                     'qa/reading-catalogue-browser.mjs', 'package-lock.json'):
            self.assertEqual(toca.modo([ruta]), 'full', ruta)


class Main(unittest.TestCase):
    def _correr(self, evento, repo):
        with tempfile.NamedTemporaryFile('r', delete=False, encoding='utf-8') as salida:
            pass
        env = {**os.environ, 'EVENT_NAME': evento, 'GITHUB_OUTPUT': salida.name}
        subprocess.run(['python', str(ROOT / 'scripts' / 'toca_catalogo.py')], cwd=repo, env=env, check=True,
                       capture_output=True)
        texto = Path(salida.name).read_text(encoding='utf-8')
        os.unlink(salida.name)
        return texto.strip()

    def test_sin_pr_o_sin_diff_es_full(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self._correr('workflow_dispatch', d), 'catalogue_mode=full')
            self.assertEqual(self._correr('pull_request', d), 'catalogue_mode=full')  # sin repo: diff ilegible

    def test_pr_lee_el_diff_contra_el_primer_padre(self):
        with tempfile.TemporaryDirectory() as d:
            git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-C', d]
            subprocess.run([*git, 'init', '-q'], check=True)
            Path(d, 'README.md').write_text('a', encoding='utf-8')
            subprocess.run([*git, 'add', '.'], check=True)
            subprocess.run([*git, 'commit', '-qm', 'a'], check=True)
            Path(d, 'README.md').write_text('b', encoding='utf-8')
            subprocess.run([*git, 'commit', '-qam', 'b'], check=True)
            self.assertEqual(self._correr('pull_request', d), 'catalogue_mode=none')


class Cableado(unittest.TestCase):
    def setUp(self):
        self.wf = yaml.safe_load((ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8'))
        self.jobs = self.wf['jobs']

    def test_el_agregador_espera_el_humo_y_valida_el_modo(self):
        gate = self.jobs['required-merge-gate']
        self.assertIn('catalogo-humo', gate['needs'])
        paso = next(s for s in gate['steps'] if 'catálogo' in s.get('name', ''))
        for par in ('none:skipped', 'data:success', 'full:success'):
            self.assertIn(f'= {par} ', paso['run'] + ' ')
        # Saltado solo con modo none o en la PR, donde lo pesado corre de noche (#2754); nunca con otro modo fuera de la PR.
        self.assertIn('test "$EVENTO:$HUMO" = pull_request:skipped', paso['run'])
        self.assertNotIn('skipped', paso['run'].replace('none:skipped', '').replace('pull_request:skipped', ''))
        self.assertIn('exit 1', paso['run'])

    def test_previa_publica_el_modo_y_trae_el_padre(self):
        previa = self.jobs['construir']  # 17/12: la previa va dentro del job de nivel 1
        self.assertIn('catalogue_mode', previa['outputs'])
        # Se busca el checkout por su acción, no por posición: el paso de borrador (ADR 0008 F2) va antes.
        checkout = [p for p in previa['steps'] if str(p.get('uses', '')).startswith('actions/checkout')]
        self.assertTrue(checkout)
        for paso in checkout:  # el segundo intento (26/12) trae lo mismo que el primero
            self.assertEqual(paso.get('with', {}).get('fetch-depth'), 2, paso.get('name'))

    def test_el_humo_corre_solo_con_modo_y_tras_construir(self):
        humo = self.jobs['catalogo-humo']
        self.assertEqual(humo['needs'], 'construir')
        self.assertIn("'full'", humo['if'])
        self.assertIn("'data'", humo['if'])


if __name__ == '__main__':
    unittest.main()
