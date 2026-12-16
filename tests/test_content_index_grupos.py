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
COMUNES = {'actions/checkout@v7', 'actions/setup-python@v7', 'Install shared Python dependencies',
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
        self.assertEqual(grupo['needs'], 'plan')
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
                sin_grupo.append(nombre)
            elif m.group(1) not in self.grupos:
                desconocido.append(f'{nombre} -> {m.group(1)}')
        self.assertEqual(sin_grupo, [], "añadir if: matrix.grupo == '<grupo>' (catalogo, paginas o general)")
        self.assertEqual(desconocido, [], f'grupos de la matriz: {self.grupos}')

    def test_ningun_grupo_vacio(self):
        usados = {SI_GRUPO.match(str(p.get('if', ''))).group(1)
                  for p in self.jobs['grupo']['steps'] if SI_GRUPO.match(str(p.get('if', '')))}
        self.assertEqual(sorted(usados), sorted(self.grupos))

    def test_el_check_content_indexes_agrega_todos_los_grupos(self):
        agregadora = self.jobs['content-indexes']
        self.assertEqual(agregadora['needs'], 'grupo')
        self.assertEqual(agregadora['if'], 'always()', 'sin always() un grupo rojo dejaría el check en «skipped»')
        self.assertIn('needs.grupo.result', str(agregadora['steps']))


if __name__ == '__main__':
    unittest.main()
