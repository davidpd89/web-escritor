"""ADR 0003 fase 1c: un QA en main espera la caché que construye «Generados en main» en vez de construir a la vez."""
from pathlib import Path
import importlib.util
import json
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

    def __init__(self, caches, runs, jobs=({'jobs': []},)):
        self.caches, self.runs, self.jobs, self.rutas = list(caches), list(runs), list(jobs), []

    def __call__(self, ruta):
        self.rutas.append(ruta)
        cola = self.caches if '/caches?' in ruta else self.jobs if '/jobs' in ruta else self.runs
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

    def test_en_pr_espera_a_la_puerta_en_su_ref(self):
        """Fase 2a: en una PR la caché la guarda `construir` de la puerta, en refs/pull/N/merge."""
        t = [0]
        api = Api([cache(), cache('generados-v3-abc')], [runs('in_progress')])
        motivo = ecm.esperar(api, 'o/r', 'generados-v3-abc', 'cabeza', plazo=100, cada=20,
                             dormir=lambda s: t.__setitem__(0, t[0] + s), reloj=lambda: t[0],
                             productor='required-merge-gate.yml', ref='refs/pull/7/merge')
        self.assertEqual(motivo, 'hay')
        self.assertIn('ref=refs/pull/7/merge', api.rutas[0])
        self.assertIn('required-merge-gate.yml/runs?head_sha=cabeza', api.rutas[1])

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

    def test_productor_en_cola_no_retiene_el_runner(self):
        api = Api([cache()], [runs('queued')])
        self.assertEqual(self.correr(api, plazo=60), 'productor-en-cola')

    def test_api_caida_o_sin_permiso_no_bloquea(self):
        api = Api([subprocess.CalledProcessError(1, 'gh')], [runs()])
        self.assertTrue(self.correr(api).startswith('error'))


def constructor(estado, arranque='2026-12-15T19:14:53Z', nombre='Construir generados'):
    return {'jobs': [{'name': 'Comprobaciones previas', 'status': 'completed'},
                     {'name': nombre, 'status': estado, 'started_at': arranque}]}


class EsperaPorEstado(unittest.TestCase):
    """15/12: el plazo fijo (15 min desde que llegaba el consumidor) vencía con `construir` aún en cola y el job
    construía otros 15 min; content-indexes (catalogo) se cancelaba a los 40 (run 49619166275)."""

    ARRANQUE = 1_800_000_000.0

    def correr(self, api, ahora_inicial, **kw):
        t = [0.0]
        return ecm.esperar(api, 'o/r', 'generados-v3-abc', 'sha1', cada=20,
                           dormir=lambda s: t.__setitem__(0, t[0] + s), reloj=lambda: t[0],
                           ahora=lambda: ahora_inicial + t[0], **kw), t[0]

    def iso(self, ts):
        from datetime import datetime, timezone
        return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace('+00:00', 'Z')

    def test_plazo_cola_del_entorno(self):
        """23/12: el job único «esperar» de content-index-check pide más plazo con PLAZO_COLA_S."""
        self.assertEqual(ecm.plazo_cola_de('600'), 600)
        for malo in (None, '', 'x', '0', '-5'):
            self.assertEqual(ecm.plazo_cola_de(malo), ecm.PLAZO_COLA_S)

    def test_caso_15_12_constructor_en_cola_construye_a_los_4_min(self):
        api = Api([cache()], [runs('in_progress')], [{'jobs': [{'name': 'Comprobaciones previas', 'status': 'queued'}]}])
        motivo, espera = self.correr(api, self.ARRANQUE)
        self.assertEqual(motivo, 'productor-en-cola')
        self.assertLessEqual(espera, ecm.PLAZO_COLA_S + 20)

    def test_constructor_en_marcha_se_espera_mas_alla_de_15_min(self):
        # Arrancó hace 10 min; la caché llega 12 min después (22 min de construcción): antes vencía a los 15.
        llegadas = [cache()] * 36 + [cache('generados-v3-abc')]
        api = Api(llegadas, [runs('in_progress')], [constructor('in_progress', self.iso(self.ARRANQUE - 600))])
        motivo, espera = self.correr(api, self.ARRANQUE)
        self.assertEqual(motivo, 'hay')
        self.assertGreater(espera, 11 * 60)

    def test_constructor_en_marcha_demasiado_tiempo(self):
        api = Api([cache()], [runs('in_progress')], [constructor('in_progress', self.iso(self.ARRANQUE - 20 * 60))])
        motivo, espera = self.correr(api, self.ARRANQUE)
        self.assertEqual(motivo, 'plazo')
        self.assertLessEqual(espera, 5 * 60 + 20)

    def test_constructor_acabado_sin_cache_no_espera(self):
        api = Api([cache()], [runs('in_progress')], [constructor('completed')])
        self.assertEqual(self.correr(api, self.ARRANQUE)[0], 'sin-productor')

    def test_productor_de_main_tambien_se_reconoce(self):
        api = Api([cache(), cache('generados-v3-abc')], [runs('in_progress')],
                  [constructor('in_progress', self.iso(self.ARRANQUE), 'Construir y guardar los generados')])
        self.assertEqual(self.correr(api, self.ARRANQUE)[0], 'hay')

    def test_los_nombres_de_los_constructores_empiezan_por_el_prefijo(self):
        import yaml
        for fichero, job in (('required-merge-gate.yml', 'construir'), ('generados-main.yml', 'construir')):
            wf = yaml.safe_load((RAIZ / '.github/workflows' / fichero).read_text(encoding='utf-8'))
            self.assertTrue(wf['jobs'][job]['name'].startswith(ecm.CONSTRUCTOR), fichero)


class EsperaSinRunner(unittest.TestCase):
    """Fase 1d (08/12): los ~45 QA de una fusión llenaban los 20 runners esperando al productor y este pasaba 22-27
    min en cola. En push a main esperan en el environment `espera-generados` (wait timer: sin runner)."""

    FUERA = {'generados-main.yml', 'deploy-pages.yml'}

    def test_quien_materializa_en_main_espera_en_el_environment(self):
        import yaml
        vistos = 0
        for ruta in sorted((RAIZ / '.github/workflows').glob('*.yml')):
            texto = ruta.read_text(encoding='utf-8')
            if ruta.name in self.FUERA or ('actions/materializar' not in texto
                                           and 'construir-como-despliegue' not in texto):
                continue
            wf = yaml.safe_load(texto)
            if not corre_en_main(ruta.name, wf):
                continue
            for nombre, job in (wf.get('jobs') or {}).items():
                if not any(u in yaml.safe_dump(job) for u in ('actions/materializar', 'construir-como-despliegue')):
                    continue
                vistos += 1
                if ruta.name in PESADAS_TRAS_DESPLEGAR:
                    with self.subTest(f'{ruta.name}:{nombre}'):
                        # Tras el despliegue no hay productor al que esperar: sin wait timer.
                        self.assertNotIn('espera-generados', str(job.get('environment')))
                    continue
                if ruta.name not in CON_ESPERA:
                    continue   # fase 1e: va en un carril (QaEnCarriles)
                with self.subTest(f'{ruta.name}:{nombre}'):
                    env = job.get('environment') or {}
                    self.assertIn("'espera-generados'", str(env.get('name')))
                    self.assertIn("github.event_name == 'push'", str(env.get('name')))
                    # Sin registro de despliegue por cada job de QA.
                    self.assertIs(env.get('deployment'), False)
        self.assertGreater(vistos, 30)

    def test_el_productor_no_espera(self):
        texto = (RAIZ / '.github/workflows/generados-main.yml').read_text(encoding='utf-8')
        self.assertNotIn('espera-generados', texto)
        self.assertNotIn('qa-main-carril', texto)


# Los que vigilan main con push siguen sin tope: esperan en el environment.
CON_ESPERA = {'main-contratos.yml'}
# Con shards (matriz) y como mucho cada `cada_horas` (config/qa-main.json): sin carril y sin espera, porque main-qa
# los lanza tras «Deploy Pages», cuando los generados ya existen (ADR 0004, corte 23/12).
PESADAS_TRAS_DESPLEGAR = {'content-index-check.yml', 'lighthouse-ci.yml', 'pa11y-baseline.yml',
                          'sitewide-reflow-qa.yml'}
CARRILES = 4


def inventario_main_qa():
    ruta = RAIZ / 'config' / 'qa-main.json'
    return json.loads(ruta.read_text(encoding='utf-8'))['workflows'] if ruta.exists() else {}


def corre_en_main(nombre, wf):
    """Corre con push a main o lo lanza main-qa tras desplegar (config/qa-main.json)."""
    return 'push' in (wf.get(True) or {}) or nombre in inventario_main_qa()


class QaEnCarriles(unittest.TestCase):
    """Fase 1e (08/12): sin tope, el QA de una fusión (~45 jobs) llenaba los 20 runners y las PR esperaban detrás
    (GitHub no da prioridades). En push a main cada QA no obligatorio entra en uno de CARRILES grupos de concurrencia
    con `queue: max`: como mucho CARRILES a la vez, el resto en cola sin runner y sin cancelarse entre sí."""

    def test_cada_qa_de_main_va_en_un_carril(self):
        import re
        import yaml
        por_carril = {}
        for ruta in sorted((RAIZ / '.github/workflows').glob('*.yml')):
            texto = ruta.read_text(encoding='utf-8')
            if ruta.name in CON_ESPERA | PESADAS_TRAS_DESPLEGAR | EsperaSinRunner.FUERA or ('actions/materializar' not in texto
                                                                   and 'construir-como-despliegue' not in texto):
                continue
            wf = yaml.safe_load(texto)
            if not corre_en_main(ruta.name, wf):
                continue
            for nombre, job in (wf.get('jobs') or {}).items():
                if not any(u in yaml.safe_dump(job) for u in ('actions/materializar', 'construir-como-despliegue')):
                    continue
                with self.subTest(f'{ruta.name}:{nombre}'):
                    conc = job.get('concurrency') or {}
                    grupo = str(conc.get('group'))
                    # Lanzada por main-qa tras desplegar (workflow_dispatch); antes, con push a main.
                    m = re.search(r"github\.event_name == '(?:push|workflow_dispatch)' && 'qa-main-carril-(\d+)'", grupo)
                    self.assertTrue(m, grupo)
                    self.assertIn(int(m.group(1)), range(1, CARRILES + 1))
                    # Fuera de main, un grupo único por run y job: ni tope ni cancelaciones entre PR.
                    self.assertIn(f"format('qa-{{0}}-{nombre}', github.run_id)", grupo)
                    # Sin queue: max un job nuevo cancelaría al pendiente del carril (de otro workflow).
                    self.assertEqual(conc.get('queue'), 'max')
                    self.assertFalse(conc.get('cancel-in-progress', False))
                    # Matriz: todas sus patas compartirían grupo y en la PR irían en serie.
                    self.assertNotIn('strategy', job)
                    # El environment con wait timer ocuparía el carril 5 min sin trabajar.
                    self.assertNotIn('environment', job)
                    por_carril[int(m.group(1))] = por_carril.get(int(m.group(1)), 0) + 1
        self.assertGreater(sum(por_carril.values()), 30)
        self.assertEqual(set(por_carril), set(range(1, CARRILES + 1)))


class Accion(unittest.TestCase):
    def test_materializar_espera_solo_en_push_y_fuera_del_productor(self):
        texto = (RAIZ / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/esperar_cache_main.py', texto)
        # En main: tras un push y cuando main-qa lanza la QA tras desplegar (workflow_dispatch, 23/12).
        self.assertIn("(github.event_name == 'push' || github.event_name == 'workflow_dispatch') && github.ref == 'refs/heads/main'", texto)
        self.assertIn("github.workflow != 'Generados en main'", texto)
        self.assertIn("steps.restore2.outputs.cache-hit != 'true'", texto)
        # En PR solo quien lo pide, y nunca la propia puerta (se esperaría a sí misma hasta el plazo).
        self.assertIn("inputs.esperar-en-pr == 'true' && github.workflow != 'Required merge gate'", texto)
        self.assertIn("'required-merge-gate.yml'", texto)
        self.assertIn("format('refs/pull/{0}/merge', github.event.pull_request.number)", texto)
        self.assertIn('github.event.pull_request.head.sha', texto)

    def test_en_pr_solo_esperan_los_obligatorios(self):
        """Los ~45 QA esperando a la vez ocuparían los 20 runners y `construir` no arrancaría."""
        import yaml
        obligatorios = {'pa11y-baseline.yml', 'lighthouse-ci.yml', 'sitewide-reflow-qa.yml', 'content-index-check.yml'}
        piden = set()
        for ruta in sorted((RAIZ / '.github/workflows').glob('*.yml')):
            for job in (yaml.safe_load(ruta.read_text(encoding='utf-8')).get('jobs') or {}).values():
                for paso in job.get('steps') or []:
                    valor = str((paso.get('with') or {}).get('esperar-en-pr'))
                    # 23/12: content-index-check pasa una expresión ('false' solo si su job «esperar» ya se rindió).
                    if paso.get('uses') == './.github/actions/materializar' and \
                            (valor == 'true' or (valor.startswith('${{') and "'true'" in valor)):
                        piden.add(ruta.name)
        self.assertEqual(piden, obligatorios)
        puerta = (RAIZ / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8')
        self.assertEqual(yaml.safe_load(puerta)['name'], 'Required merge gate')
        self.assertIn('construir:', puerta)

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
            if not corre_en_main(ruta.name, wf):
                continue
            # Permiso efectivo de cada job que materializa: el suyo si declara permissions, si no el del workflow.
            # Con varios jobs va en el job (Sonar S8264: mínimo privilegio por job).
            for nombre, job in (wf.get('jobs') or {}).items():
                if not any(u in yaml.safe_dump(job) for u in ('actions/materializar', 'construir-como-despliegue')):
                    continue
                efectivo = job['permissions'] if 'permissions' in job else wf.get('permissions')
                with self.subTest(f'{ruta.name}:{nombre}'):
                    # write incluye read (atlas-directory-sync despacha workflows).
                    self.assertIn((efectivo or {}).get('actions'), ('read', 'write'))


if __name__ == '__main__':
    unittest.main()
