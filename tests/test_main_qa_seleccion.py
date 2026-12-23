"""Orquestador de la QA de main (ADR 0004, corte 23/12): semántica de filtros de GitHub, decisión por QA e inventario."""
import importlib.util
import json
import unittest
from datetime import datetime, timezone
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

    def test_argumentos_solo_sha_y_salida_fija(self):
        bueno = 'a' * 40
        self.assertEqual(sel.sha(bueno), bueno)
        for malo in ('--output=/tmp/x', 'HEAD~1', 'a' * 39, ''):
            with self.assertRaises(ValueError):
                sel.sha(malo)
        self.assertFalse(sel.es_ancestro('--help', bueno))
        with self.assertRaises(SystemExit):
            sel.main(['--head', bueno, '--salida', '../x.json'])


AHORA = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
H, B = 'h' * 40, 'b' * 40


def runs(*lista):
    return lambda _ruta: {'workflow_runs': [{'head_branch': 'main', **r} for r in lista]}


class Decidir(unittest.TestCase):
    def decidir(self, entrada, consultar, ancestro=lambda a, b: a == B, diff=lambda _b, _h: ['qa/x.mjs']):
        return sel.decidir('q.yml', entrada, H, AHORA, consultar, ancestro, diff)

    def test_base_es_el_ultimo_run_no_cancelado(self):
        consultar = runs({'head_sha': 'x' * 40, 'conclusion': 'cancelled', 'created_at': '2026-12-23T11:00:00Z'},
                         {'head_sha': B, 'conclusion': 'failure', 'created_at': '2026-12-23T10:00:00Z'})
        self.assertEqual(self.decidir({'paths': ['qa/**']}, consultar), (True, 'cambia lo suyo desde bbbbbbbbbbbb', B))
        self.assertFalse(self.decidir({'paths': ['docs/**']}, consultar)[0])

    def test_sin_run_previo_o_base_ajena_se_lanza(self):
        self.assertTrue(self.decidir({'paths': ['docs/**']}, runs())[0])
        ajena = runs({'head_sha': 'z' * 40, 'conclusion': 'success', 'created_at': '2026-12-23T10:00:00Z'})
        self.assertEqual(self.decidir({'paths': ['docs/**']}, ajena, ancestro=lambda a, b: False)[:1], (True,))

    def test_ya_probada_en_este_sha_o_en_uno_posterior(self):
        mismo = runs({'head_sha': H, 'conclusion': None, 'created_at': '2026-12-23T11:59:00Z'})
        self.assertFalse(self.decidir({'paths': ['**']}, mismo)[0])
        posterior = runs({'head_sha': B, 'conclusion': 'success', 'created_at': '2026-12-23T10:00:00Z'})
        self.assertFalse(self.decidir({'paths': ['**']}, posterior, ancestro=lambda a, b: (a, b) == (H, B))[0])

    def test_cada_horas_aplaza_sin_mover_la_base(self):
        reciente = runs({'head_sha': B, 'conclusion': 'success', 'created_at': '2026-12-23T10:30:00Z'})
        si, motivo, base = self.decidir({'paths': ['**'], 'cada_horas': 4}, reciente)
        self.assertEqual((si, base), (False, B))
        self.assertIn('aplazada', motivo)
        viejo = runs({'head_sha': B, 'conclusion': 'success', 'created_at': '2026-12-23T07:00:00Z'})
        self.assertTrue(self.decidir({'paths': ['**'], 'cada_horas': 4}, viejo)[0])

    def test_si_la_api_falla_se_lanza(self):
        def caida(_ruta):
            raise OSError('sin red')
        decision = sel.plan(H, {'q.yml': {'paths': ['**']}}, AHORA, caida)
        self.assertTrue(decision['q.yml'][0])

    def test_lanzar_pasa_base_solo_a_quien_la_declara(self):
        llamadas = []
        for wf in ('recommendations-browser-qa.yml', 'cuaderno-browser-qa.yml'):
            sel.lanzar(wf, B, consultar=lambda ruta, datos=None: llamadas.append((ruta, datos)))
        self.assertEqual(llamadas[0], ('actions/workflows/recommendations-browser-qa.yml/dispatches',
                                       {'ref': 'main', 'inputs': {'base_sha': B}}))
        self.assertEqual(llamadas[1], ('actions/workflows/cuaderno-browser-qa.yml/dispatches', {'ref': 'main'}))


class Inventario(unittest.TestCase):
    WF = RAIZ / '.github' / 'workflows'

    def test_inventario_real(self):
        inv = sel.entradas()
        self.assertGreater(len(inv), 40)
        for wf, entrada in inv.items():
            with self.subTest(wf):
                datos = yaml.safe_load((self.WF / wf).read_text(encoding='utf-8'))
                on = datos.get(True) or {}
                self.assertNotIn('push', on, 'la QA de la web no compite con el despliegue (ADR 0004)')
                self.assertIn('workflow_dispatch', on, 'main-qa la lanza con workflow_dispatch')
                for p in entrada['paths']:
                    self.assertFalse(set(p) & set('?+[{'), f'patrón {p} fuera de la semántica implementada')
                self.assertNotIn('github.event.before', (self.WF / wf).read_text(encoding='utf-8'),
                                 'sin push no hay event.before: la base llega en inputs.base_sha')

    def test_todo_carril_esta_en_el_inventario(self):
        carriles = {p.name for p in self.WF.glob('*.yml') if "'qa-main-carril-" in p.read_text(encoding='utf-8')}
        # postdeploy-deep-audit ya corre tras cada despliegue con su propio workflow_run.
        self.assertEqual(carriles - set(sel.entradas()), {'postdeploy-deep-audit.yml'})

    def test_orquestador_tras_desplegar_y_sin_cancelar(self):
        texto = (self.WF / sel.ORQUESTADOR).read_text(encoding='utf-8')
        on = yaml.safe_load(texto)[True]
        self.assertNotIn('push', on)
        self.assertEqual(on['workflow_run']['workflows'], ['Deploy Pages'])
        self.assertEqual(on['workflow_run']['branches'], ['main'])
        self.assertIn("github.event.workflow_run.conclusion == 'success'", texto)
        self.assertIn('github.event.workflow_run.head_sha', texto)
        self.assertIn('group: main-qa', texto)
        self.assertIn('cancel-in-progress: false', texto)

    def test_config_es_json_valido_con_paths(self):
        datos = json.loads((RAIZ / 'config' / 'qa-main.json').read_text(encoding='utf-8'))
        for wf, entrada in datos['workflows'].items():
            self.assertTrue(entrada['paths'], wf)
            self.assertIsInstance(entrada.get('cada_horas', 1), int)


if __name__ == '__main__':
    unittest.main()
