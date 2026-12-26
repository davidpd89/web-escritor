"""content-index-check.yml reparte sus chequeos en grupos paralelos (02/12/2026).

En serie sumaban ~30 min y crecían con cada noche de carga. Ahora cada paso declara su grupo de la matriz. Este
contrato cubre la clase de fallo del reparto a mano: un chequeo nuevo sin grupo correría en todos (triple coste), uno
con un grupo que no está en la matriz no correría nunca y pasaría en verde sin mirar nada.
"""
import json
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))
WF = ROOT / '.github' / 'workflows' / 'content-index-check.yml'
# Preparación que necesitan todos los grupos; cualquier otro paso es un chequeo y va en un único grupo.
COMUNES = {'Checkout', 'actions/setup-python@v7', 'Install shared Python dependencies',
           'Materializar generados', 'Lanzar chequeos en paralelo'}
# El grupo va primero; después puede haber condiciones extra (p. ej. «&& github.event_name != 'pull_request'»).
SI_GRUPO = re.compile(r"^matrix\.grupo == '([a-z]+)'(?: && .+)?$")


class Grupos(unittest.TestCase):
    def setUp(self):
        self.jobs = yaml.safe_load(WF.read_text(encoding='utf-8'))['jobs']
        # La matriz sale del plan (suite indices); el literal por defecto es la matriz completa si el plan cae.
        matriz = self.jobs['grupo']['strategy']['matrix']['grupo']
        m = re.fullmatch(r"\$\{\{ fromJSON\(needs\.plan\.outputs\.grupos \|\| '(\[.*\])'\) \}\}", matriz)
        self.assertIsNotNone(m, f'matriz sin valor por defecto: {matriz!r}')
        self.grupos = json.loads(m.group(1))

    def test_el_plan_decide_y_los_omitidos_dan_el_mismo_check(self):
        self.assertEqual(self.jobs['plan'], {'uses': './.github/workflows/ci-plan.yml', 'with': {'suite': 'indices'}})
        grupo, omitido = self.jobs['grupo'], self.jobs['omitido']
        self.assertEqual(grupo['needs'], ['plan', 'esperar'])
        self.assertEqual(grupo['if'], "${{ !cancelled() && needs.plan.outputs.borrador != 'true' }}", 'plan caído = matriz completa, no grupos saltados')
        self.assertEqual(omitido['name'], grupo['name'], 'los checks obligatorios se llaman igual en los dos jobs')
        self.assertEqual(omitido['strategy']['matrix']['grupo'], '${{ fromJSON(needs.plan.outputs.omitidos) }}')
        self.assertIn("needs.plan.outputs.omitidos != '[]'", omitido['if'])
        self.assertFalse(any('uses' in p for p in omitido['steps']), 'el omitido no hace checkout ni instala nada')

    def test_catalogo_y_paginas_no_leen_lo_que_el_plan_considera_no_publicado(self):
        # El plan salta estos grupos si la PR solo toca .ci/, docs/, tests/, *.md o .github/ ajeno: un chequeo de
        # esos grupos que leyera uno de esos ficheros dejaría de ejecutarse cuando cambia.
        import ci_plan
        for paso in self.jobs['grupo']['steps']:
            m = SI_GRUPO.match(str(paso.get('if', '')))
            if not m or m.group(1) in ci_plan.INDICES_SIEMPRE:
                continue
            for token in re.findall(r'[\w./-]+', str(paso.get('run', '')) + str(paso.get('with', ''))):
                self.assertIsNone(ci_plan.INDICES_NO_PUBLICADO.search(token),
                                  f'{paso.get("name")}: usa {token}, que el plan da por no publicado')

    def test_cada_chequeo_en_un_grupo_que_existe(self):
        sin_grupo, desconocido = [], []
        for paso in self.jobs['grupo']['steps']:
            nombre = paso.get('name') or paso.get('uses')
            if nombre in COMUNES:
                self.assertNotIn('if', paso, f'{nombre} es común a todos los grupos')
                continue
            m = SI_GRUPO.match(str(paso.get('if', '')))
            if not m:
                if nombre != 'Checkout (segundo intento)':  # solo corre si el primero falla; vale para todos los grupos
                    sin_grupo.append(nombre)
            elif m.group(1) not in self.grupos:
                desconocido.append(f'{nombre} -> {m.group(1)}')
        self.assertEqual(sin_grupo, [], "añadir if: matrix.grupo == '<grupo>' (catalogo, paginas o general)")
        self.assertEqual(desconocido, [], f'grupos de la matriz: {self.grupos}')

    def test_ningun_grupo_vacio(self):
        usados = {SI_GRUPO.match(str(p.get('if', ''))).group(1)
                  for p in self.jobs['grupo']['steps'] if SI_GRUPO.match(str(p.get('if', '')))}
        self.assertEqual(sorted(usados), sorted(self.grupos))

    def test_un_solo_job_espera_al_constructor_y_no_bloquea(self):
        """23/12: los tres grupos esperaban cada uno con su runner parado (1.012 min/día). Espera un job solo; si se
        salta o falla, los grupos corren igual y el check obligatorio nunca queda en «skipped»."""
        esperar = self.jobs['esperar']
        self.assertEqual(esperar['needs'], 'plan')
        self.assertIn('!cancelled()', esperar['if'])
        self.assertIn("needs.plan.outputs.borrador != 'true'", esperar['if'])
        self.assertIn("github.event_name == 'pull_request'", esperar['if'])
        self.assertIn('!cancelled()', self.jobs['grupo']['if'], 'sin !cancelled() un «esperar» saltado saltaría los grupos')
        self.assertEqual(esperar['permissions'].get('actions'), 'read')
        self.assertNotIn('content-indexes', self.jobs, 'el agregador no obligatorio se sustituyó por «esperar»')
        paso = next(p for p in esperar['steps'] if p.get('id') == 'esperar')
        self.assertEqual(paso['env']['PRODUCTOR'], 'required-merge-gate.yml')
        materializar = next(p for p in self.jobs['grupo']['steps'] if p.get('name') == 'Materializar generados')
        self.assertIn("needs.esperar.outputs.hay == 'false'", str(materializar['with']['esperar-en-pr']))

    def test_la_clave_que_espera_es_la_de_materializar(self):
        accion = yaml.safe_load((ROOT / '.github' / 'actions' / 'materializar' / 'action.yml').read_text(encoding='utf-8'))
        restore = next(p for p in accion['runs']['steps'] if p.get('id') == 'restore')
        prefijo = restore['with']['key'].split('${{')[0]
        paso = next(p for p in self.jobs['esperar']['steps'] if p.get('id') == 'esperar')
        self.assertEqual(paso['env']['CLAVE'].split('${{')[0], prefijo,
                         'si cambia la versión de la caché en materializar, cámbiala también en «esperar»')

if __name__ == '__main__':
    unittest.main()
