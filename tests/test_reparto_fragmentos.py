"""Las QA que recorren todas las páginas sacan su número de fragmentos del tamaño del catálogo (02/12/2026).

Con 4 y 8 fragmentos fijos, cada noche de carga acercaba cada fragmento a su corte hasta que uno se cancelaba y
bloqueaba PR sanas. Estos tests cubren la clase de fallo: el reparto crece con las páginas y ningún workflow vuelve a
fijar SHARD_TOTAL a mano.
"""
import importlib.util
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('reparto_fragmentos', ROOT / 'scripts' / 'reparto_fragmentos.py')
reparto = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reparto)


class Reparto(unittest.TestCase):
    def test_cada_fragmento_queda_bajo_su_objetivo_aunque_el_catalogo_crezca(self):
        for nombre, cfg in reparto.QA.items():
            for n in (100, 18_682, 50_000, 200_000):
                total = reparto.numero_fragmentos(n, **cfg)
                por_fragmento = cfg['arranque_s'] + n / total * cfg['s_por_pagina']
                self.assertLessEqual(por_fragmento, cfg['objetivo_s'] + 1, f'{nombre} con {n} páginas')

    def test_mas_paginas_nunca_dan_menos_fragmentos(self):
        cfg = reparto.QA['parity']
        anteriores = [reparto.numero_fragmentos(n, **cfg) for n in range(0, 60_000, 997)]
        self.assertEqual(anteriores, sorted(anteriores))
        self.assertEqual(reparto.numero_fragmentos(0, **cfg), 1)

    def test_la_rotacion_solo_reparte_las_fichas(self):
        lista = ['index.html', 'blog/a/index.html'] + [f'recomendaciones/libros/l{i}/index.html' for i in range(70)] \
            + [f'recomendaciones/autores/a{i}/index.html' for i in range(7)] + ['recomendaciones/libros/index.html']
        self.assertEqual(reparto.a_recorrer(lista, 7), 3 + 10 + 1)
        self.assertEqual(reparto.a_recorrer(lista, 1), len(lista))

    def test_mismo_criterio_de_ficha_que_la_rotacion_del_navegador(self):
        js = (ROOT / 'qa' / 'reflow-detail-rotation.mjs').read_text(encoding='utf-8')
        self.assertIn(r'/^\/recomendaciones\/(libros|autores|editoriales)\/[^/]+\/$/', js,
                      'si cambia DETAIL_ROUTE, actualizar FICHA en scripts/reparto_fragmentos.py')


class Workflows(unittest.TestCase):
    def test_ningun_workflow_fija_el_numero_de_fragmentos(self):
        malos = []
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            texto = wf.read_text(encoding='utf-8')
            for n, linea in enumerate(texto.splitlines(), 1):
                if re.search(r'SHARD_TOTAL:\s*[\'"]?\d', linea):
                    malos.append(f'{wf.name}:{n}')
        self.assertEqual(malos, [], 'SHARD_TOTAL debe salir de needs.plan.outputs.total (scripts/reparto_fragmentos.py)')

    def test_el_plan_y_los_fragmentos_usan_la_misma_qa(self):
        for wf, qa in (('section-context-parity-qa.yml', 'parity'), ('sitewide-reflow-qa.yml', 'reflow')):
            jobs = yaml.safe_load((ROOT / '.github/workflows' / wf).read_text(encoding='utf-8'))['jobs']
            plan = ' '.join(str(p.get('run', '')) for p in jobs['plan']['steps'])
            self.assertIn(f'reparto_fragmentos.py {qa}', plan, wf)
            fragmentos = [j for j in jobs.values() if 'needs.plan.outputs.matriz' in str(j.get('strategy', ''))]
            self.assertEqual(len(fragmentos), 1, wf)

    def test_la_rotacion_del_reflow_tiene_una_sola_fuente(self):
        texto = (ROOT / '.github/workflows/sitewide-reflow-qa.yml').read_text(encoding='utf-8')
        self.assertEqual(texto.count('REFLOW_DETAIL_ROTATION:'), 1, 'definirla solo en el env del workflow')
        self.assertIn('REFLOW_DETAIL_ROTATION', yaml.safe_load(texto)['env'])


if __name__ == '__main__':
    unittest.main()
