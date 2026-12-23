"""Contrato de scripts/seo_grupos.py (D4, tarea 0): grupos de medición estables y por obra."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('seo_grupos', ROOT / 'scripts' / 'seo_grupos.py')
sg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sg)

IDS = [f'isbn-978840000{i:04d}' for i in range(2000)]
# Tres obras sintéticas con varias ediciones cada una (como data/reading-works.json).
EDICIONES = {IDS[0]: 'w_1', IDS[1]: 'w_1', IDS[2]: 'w_1', IDS[10]: 'w_2', IDS[11]: 'w_2', IDS[500]: 'w_3', IDS[1999]: 'w_3'}


class SeoGruposTest(unittest.TestCase):
    def test_el_grupo_no_cambia_entre_ejecuciones(self):
        """Mismo resultado en otro proceso de Python (con otra semilla de hash): nada de hash() ni azar."""
        aqui = sg.asignar(IDS, EDICIONES)
        codigo = ('import importlib.util, json, sys; s = importlib.util.spec_from_file_location("g", sys.argv[1]); '
                  'g = importlib.util.module_from_spec(s); s.loader.exec_module(g); d = json.load(sys.stdin); '
                  'print(json.dumps(g.asignar(d["ids"], d["ediciones"])))')
        otro = subprocess.run([sys.executable, '-c', codigo, str(ROOT / 'scripts' / 'seo_grupos.py')],
                              input=json.dumps({'ids': IDS, 'ediciones': EDICIONES}), capture_output=True, text=True,
                              check=True, env={**os.environ, 'PYTHONHASHSEED': '12345'})
        self.assertEqual(json.loads(otro.stdout), aqui)
        self.assertEqual(sg.asignar(IDS, EDICIONES), aqui)

    def test_valores_fijados(self):
        """Si cambian la sal, el hash o los cubos, se reparte de nuevo todo el experimento: este test lo impide."""
        self.assertEqual([sg.cubo(w) for w in ('w_000001', 'isbn-9788418173110', 'w_000125')], [18, 47, 84])
        self.assertEqual(sg.grupo('w_000001'), 'control')

    def test_todas_las_ediciones_de_una_obra_en_el_mismo_grupo(self):
        for fase in (0, *sg.FASES):
            asignacion = sg.asignar(IDS, EDICIONES, fase)
            for wid in set(EDICIONES.values()):
                grupos = {asignacion[i] for i, w in EDICIONES.items() if w == wid}
                self.assertEqual(len(grupos), 1, (wid, fase, grupos))

    def test_publicar_otras_fichas_no_mueve_a_nadie(self):
        todo = sg.asignar(IDS, EDICIONES)
        parte = sg.asignar(IDS[:300], EDICIONES)
        self.assertEqual(parte, {i: todo[i] for i in IDS[:300]})

    def test_control_estable_y_las_fases_solo_anaden(self):
        anterior = set()
        control = {i for i in IDS if sg.grupo_libro(i, EDICIONES, 10) == 'control'}
        for fase in sg.FASES:
            a = sg.asignar(IDS, EDICIONES, fase)
            self.assertEqual({i for i, g in a.items() if g == 'control'}, control)
            tratados = {i for i, g in a.items() if g == 'tratamiento'}
            self.assertLessEqual(anterior, tratados, fase)
            anterior = tratados
        self.assertEqual(set(IDS) - control, anterior)  # al 100 % se trata todo lo que no es control
        self.assertTrue(0.15 < len(control) / len(IDS) < 0.25, len(control))

    def test_informe_suma_gsc_clasico_e_ia_por_grupo(self):
        a, b = IDS[0], IDS[1]  # misma obra, mismo grupo
        g = sg.grupo_libro(a, EDICIONES)
        fila = lambda i, c, imp: {'keys': [f'https://davidportodiaz.com/recomendaciones/libros/x-{i[5:]}/'],
                                  'clicks': c, 'impressions': imp}
        gsc = {'desde': '2026-11-22', 'hasta': '2026-12-19',
               'todas_las_paginas': [fila(a, 3, 100), fila(b, 1, 50),
                                     {'keys': ['https://davidportodiaz.com/editoriales/'], 'clicks': 99, 'impressions': 999}],
               'ia': {'paginas': [fila(a, 2, 40)], 'todas_las_paginas': [fila(a, 2, 40), fila(b, 1, 10)]}}
        clasico = sg.sumar(gsc['todas_las_paginas'], EDICIONES)
        self.assertEqual((clasico[g]['clics'], clasico[g]['impresiones'], clasico[g]['paginas']), (4, 150, 2))
        self.assertEqual(sum(x['clics'] for x in clasico.values()), 4)  # las páginas que no son ficha no cuentan
        texto = sg.informe(gsc, EDICIONES, fichas=[a, b])
        self.assertIn('Búsqueda clásica', texto)
        self.assertIn('Funciones de IA (generativeAi)', texto)
        self.assertIn(f'| {g} | 2 | 2 | 3 | 50 | 6.00% |', texto)

    def test_main_sin_informe_gsc_no_falla(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(sg.main(['--gsc', str(Path(d) / 'no.json'), '--sin-catalogo']), 0)


if __name__ == '__main__':
    unittest.main()
