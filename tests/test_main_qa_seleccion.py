"""Selector de QA de main (ADR 0004, P1 fase sombra): semántica de filtros de GitHub e inventario real."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('main_qa_seleccion', RAIZ / 'scripts' / 'main_qa_seleccion.py')
sel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sel)


class Filtros(unittest.TestCase):
    def casa(self, fichero, *paths):
        return sel.incluido(fichero, sel.compilar(list(paths)))

    def test_asterisco_no_cruza_barra(self):
        self.assertTrue(self.casa('docs/a.md', 'docs/*'))
        self.assertFalse(self.casa('docs/x/a.md', 'docs/*'))

    def test_doble_asterisco_cruza_y_casa_en_raiz(self):
        self.assertTrue(self.casa('docs/x/a.md', 'docs/**'))
        self.assertTrue(self.casa('a.js', '**/*.js'))
        self.assertTrue(self.casa('x/y/a.js', '**/*.js'))
        self.assertFalse(self.casa('a.json', '**/*.js'))

    def test_decide_el_ultimo_que_casa(self):
        self.assertFalse(self.casa('lecturas/x.html', 'lecturas/**', '!lecturas/*.html'))
        self.assertTrue(self.casa('lecturas/x.html', '!lecturas/*.html', 'lecturas/**'))
        self.assertTrue(self.casa('lecturas/a/x.html', 'lecturas/**', '!lecturas/*.html'))

    def test_solo_negacion_no_incluye(self):
        self.assertFalse(self.casa('a.md', '!docs/**'))

    def test_punto_literal(self):
        self.assertFalse(self.casa('styleXcss', 'style.css'))


class Seleccion(unittest.TestCase):
    INV = {'a.yml': ['qa/**', 'site.css'], 'b.yml': ['**'], 'c.yml': ['docs/**', '!docs/**/*.md']}

    def test_selecciona_por_ficheros(self):
        self.assertEqual(sel.seleccionar(['qa/x.mjs'], self.INV), ['a.yml', 'b.yml'])
        self.assertEqual(sel.seleccionar(['docs/x/y.md'], self.INV), ['b.yml'])
        self.assertEqual(sel.seleccionar([], self.INV), [])

    def test_base_validada_salta_no_ancestros_y_el_propio(self):
        runs = {'workflow_runs': [{'head_sha': 'H'}, {'head_sha': 'X'}, {'head_sha': 'B'}]}
        base = sel.base_validada('H', consultar=lambda _r: runs, ancestro=lambda a, _b: a == 'B')
        self.assertEqual(base, 'B')
        self.assertIsNone(sel.base_validada('H', consultar=lambda _r: {'workflow_runs': []}))

    def test_disparados_espera_a_que_la_lista_se_estabilice(self):
        respuestas = iter([[{'path': '.github/workflows/a.yml'}],
                           [{'path': '.github/workflows/a.yml'}, {'path': '.github/workflows/b.yml'},
                            {'path': '.github/workflows/otro.yml'}],
                           [{'path': '.github/workflows/a.yml'}, {'path': '.github/workflows/b.yml'}]])
        vistos = sel.disparados_por_github('H', self.INV, consultar=lambda _r: {'workflow_runs': next(respuestas)},
                                           esperas=(0, 0, 0))
        self.assertEqual(vistos, ['a.yml', 'b.yml'])

    def test_argumentos_solo_sha_y_salida_fija(self):
        bueno = 'a' * 40
        self.assertEqual(sel.sha(bueno), bueno)
        for malo in ('--output=/tmp/x', 'HEAD~1', 'a' * 39, ''):
            with self.assertRaises(ValueError):
                sel.sha(malo)
        self.assertEqual(sel.base_o_modo('0' * 40), '0' * 40)
        self.assertEqual(sel.base_o_modo('auto'), 'auto')
        self.assertFalse(sel.es_ancestro('--help', bueno))
        with self.assertRaises(SystemExit):
            sel.main(['--head', bueno, '--salida', '../x.json'])

    def test_informe_marca_cobertura_perdida(self):
        texto = sel.informe(['a.yml'], ['a.yml', 'b.yml'])
        self.assertIn('Paridad: NO', texto)
        self.assertIn('b.yml', texto)


class Inventario(unittest.TestCase):
    def test_lee_paths_de_push_de_los_carriles(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'q.yml').write_text(
                "on:\n  push:\n    branches: [main]\n    paths: ['qa/**', '!qa/x']\n"
                "jobs:\n  j:\n    concurrency:\n      group: ${{ github.event_name == 'push' && 'qa-main-carril-1' || 'x' }}\n",
                encoding='utf-8')
            Path(d, 'otro.yml').write_text("on:\n  push:\n    branches: [main]\njobs: {}\n", encoding='utf-8')
            self.assertEqual(sel.suites(Path(d)), {'q.yml': ['qa/**', '!qa/x']})

    def test_inventario_real_coincide_con_los_carriles(self):
        inv = sel.suites()
        # Solo las que corren en push a main: desde #2754 las QA pesadas van de noche (schedule) y conservan la marca
        # de carril sin efecto; el orquestador no debe llamarlas tras cada fusión.
        carriles = []
        for p in (RAIZ / '.github' / 'workflows').glob('*.yml'):
            texto = p.read_text(encoding='utf-8')
            on = yaml.safe_load(texto).get(True) or {}
            if "'qa-main-carril-" in texto and isinstance(on, dict) and 'push' in on:
                carriles.append(p.name)
        self.assertEqual(sorted(inv), sorted(carriles))
        self.assertLessEqual(len(inv), 50, 'una llamada reutilizable por QA: límite de 50 por run')
        for wf, pats in inv.items():
            for p in pats:
                self.assertFalse(set(p) & set('?+[{'), f'{wf}: patrón {p} fuera de la semántica implementada')

    def test_orquestador_en_sombra_no_cancela(self):
        ruta = RAIZ / '.github' / 'workflows' / sel.ORQUESTADOR
        texto = ruta.read_text(encoding='utf-8')
        self.assertIn('group: main-qa', texto)
        self.assertIn('cancel-in-progress: false', texto)


if __name__ == '__main__':
    unittest.main()
