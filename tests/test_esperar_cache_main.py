"""ADR 0003 fase 1c: un QA en main espera la caché que construye «Generados en main» en vez de construir a la vez."""
from pathlib import Path
import importlib.util
import subprocess
import sys
import unittest

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('esperar_cache_main', RAIZ / 'scripts/esperar_cache_main.py')
ecm = importlib.util.module_from_spec(spec)
sys.modules['esperar_cache_main'] = ecm
spec.loader.exec_module(ecm)


class Api:
    """Respuestas por consulta: cada llamada a caches/runs toma la siguiente de su lista (la última se repite)."""

    def __init__(self, caches, runs):
        self.caches, self.runs, self.rutas = list(caches), list(runs), []

    def __call__(self, ruta):
        self.rutas.append(ruta)
        cola = self.caches if '/caches?' in ruta else self.runs
        valor = cola.pop(0) if len(cola) > 1 else cola[0]
        if isinstance(valor, Exception):
            raise valor
        return valor


def cache(*claves):
    return {'actions_caches': [{'key': c} for c in claves]}


def runs(*estados):
    return {'workflow_runs': [{'status': e} for e in estados]}


class Esperar(unittest.TestCase):
    def correr(self, api, plazo=100):
        t = [0]
        return ecm.esperar(api, 'o/r', 'generados-v3-abc', 'sha1', plazo=plazo, cada=20,
                           dormir=lambda s: t.__setitem__(0, t[0] + s), reloj=lambda: t[0])

    def test_llega_mientras_construye_main_contratos(self):
        api = Api([cache(), cache(), cache('generados-v3-abc')], [runs('in_progress')])
        self.assertEqual(self.correr(api), 'hay')
        self.assertIn('ref=refs/heads/main', api.rutas[0])
        self.assertIn('generados-main.yml/runs?head_sha=sha1', api.rutas[1])

    def test_sin_productor_construye_ya(self):
        api = Api([cache()], [runs('completed')])
        self.assertEqual(self.correr(api), 'sin-productor')

    def test_la_guardo_entre_las_dos_consultas(self):
        api = Api([cache(), cache('generados-v3-abc')], [runs('completed')])
        self.assertEqual(self.correr(api), 'hay')

    def test_clave_parecida_no_vale(self):
        """La API filtra por prefijo: generados-v3-abc también devuelve generados-v3-abcd."""
        api = Api([cache('generados-v3-abcd')], [runs()])
        self.assertEqual(self.correr(api), 'sin-productor')

    def test_plazo_vencido(self):
        api = Api([cache()], [runs('queued')])
        self.assertEqual(self.correr(api, plazo=60), 'plazo')

    def test_api_caida_o_sin_permiso_no_bloquea(self):
        api = Api([subprocess.CalledProcessError(1, 'gh')], [runs()])
        self.assertTrue(self.correr(api).startswith('error'))


class Accion(unittest.TestCase):
    def test_materializar_espera_solo_en_push_y_fuera_del_productor(self):
        texto = (RAIZ / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/esperar_cache_main.py', texto)
        self.assertIn("github.event_name == 'push'", texto)
        self.assertIn("github.workflow != 'Generados en main'", texto)
        self.assertIn("steps.restore2.outputs.cache-hit != 'true'", texto)

    def test_el_productor_conserva_su_nombre(self):
        import yaml
        wf = yaml.safe_load((RAIZ / '.github/workflows/generados-main.yml').read_text(encoding='utf-8'))
        self.assertEqual(wf['name'], 'Generados en main')
        push = wf[True]['push']
        self.assertEqual(push['branches'], ['main'])
        self.assertNotIn('paths', push)
        self.assertIs(wf['concurrency']['cancel-in-progress'], False)

    def test_quien_materializa_en_main_puede_esperar(self):
        import yaml
        for ruta in sorted((RAIZ / '.github/workflows').glob('*.yml')):
            texto = ruta.read_text(encoding='utf-8')
            if ruta.name == 'generados-main.yml' or 'actions/materializar' not in texto and 'construir-como-despliegue' not in texto:
                continue
            wf = yaml.safe_load(texto)
            if 'push' not in (wf.get(True) or {}):
                continue
            with self.subTest(ruta.name):
                self.assertEqual((wf.get('permissions') or {}).get('actions'), 'read')


if __name__ == '__main__':
    unittest.main()
