"""content-index-check.yml reparte sus chequeos en grupos paralelos (02/12/2026).

En serie sumaban ~30 min y crecían con cada noche de carga. Ahora cada paso declara su grupo de la matriz. Este
contrato cubre la clase de fallo del reparto a mano: un chequeo nuevo sin grupo correría en todos (triple coste), uno
con un grupo que no está en la matriz no correría nunca y pasaría en verde sin mirar nada.
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows' / 'content-index-check.yml'
# Preparación que necesitan todos los grupos; cualquier otro paso es un chequeo y va en un único grupo.
COMUNES = {'actions/checkout@v7', 'actions/setup-python@v7', 'Install shared Python dependencies',
           'Materializar generados'}
SI_GRUPO = re.compile(r"^matrix\.grupo == '([a-z]+)'$")


class Grupos(unittest.TestCase):
    def setUp(self):
        self.jobs = yaml.safe_load(WF.read_text(encoding='utf-8'))['jobs']
        self.grupos = self.jobs['grupo']['strategy']['matrix']['grupo']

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
