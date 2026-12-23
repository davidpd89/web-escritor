"""ADR 0009: la arquitectura de CI sale de UN fichero (config/checks-requeridos.json) y los demás lo siguen.

- Los checks obligatorios del ruleset esperado, los workflows con `pull_request` y los que corren tras fusionar
  coinciden con ese fichero; si no, este contrato falla.
- La puerta de la PR tiene un presupuesto de jobs; la QA pesada vive en main (coalescente) y de noche.
- La métrica diaria (pulso) lleva el SLO del fichero.
- La puerta (`required-merge-gate.yml`) tiene tope de jobs y de niveles, y ningún job de menos de 90 s de p50 sin un
  comentario `# corto: <motivo>` (17/12, .ci/puerta-jobs-cortos-2026-12-17.md).

El job `previa` de la puerta ejecuta la copia de `origin/main` de este test contra los ficheros de la PR
(`CI_ARQ_ROOT`): un cambio no puede aflojar a la vez la política y su test.
"""
from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(os.environ.get('CI_ARQ_ROOT') or Path(__file__).resolve().parents[1])
WORKFLOWS = ROOT / '.github' / 'workflows'
SUITES_PESADAS = {'pa11y', 'lighthouse', 'reflow', 'visual', 'indices'}  # visual e indices: 23/12
DOS_PR = ('Regla: cambio de política de CI en dos PR: 1) el test acepta antiguo y nuevo, '
          '2) el cambio de workflow; ver ADR 0009.')


def config() -> dict:
    return json.loads((ROOT / 'config' / 'checks-requeridos.json').read_text(encoding='utf-8'))


def workflow(nombre: str) -> dict:
    return yaml.safe_load((WORKFLOWS / nombre).read_text(encoding='utf-8')) or {}


def disparadores(datos: dict) -> dict:
    on = datos.get(True, datos.get('on')) or {}
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return dict.fromkeys(on)
    return on


def contextos(nombre: str) -> list[re.Pattern]:
    """Patrones de los nombres de check que da un workflow: `name` del job (o su id) con las expresiones como `.+`."""
    out = []
    for job_id, job in (workflow(nombre).get('jobs') or {}).items():
        texto = str(job.get('name') or job_id)
        out.append(re.compile('^' + '.+'.join(re.escape(p) for p in re.split(r'\$\{\{.*?\}\}', texto)) + '$'))
    return out


def qa_tras_desplegar() -> dict:
    """Inventario de config/qa-main.json (ADR 0004, corte 23/12): la QA de main que lanza main-qa tras desplegar."""
    ruta = ROOT / 'config' / 'qa-main.json'
    return json.loads(ruta.read_text(encoding='utf-8'))['workflows'] if ruta.exists() else {}


def lanzada_tras_desplegar(nombre: str) -> bool:
    orq = disparadores(workflow('main-qa.yml'))
    return nombre in qa_tras_desplegar() and 'Deploy Pages' in str((orq.get('workflow_run') or {}).get('workflows'))


def da_contexto(nombre: str, contexto: str) -> bool:
    return any(p.match(contexto) for p in contextos(nombre))


def niveles_de(jobs: dict) -> dict[str, int]:
    """Nivel de cada job por sus `needs` (1 = arranca con el run)."""
    memo: dict[str, int] = {}

    def nivel(jid: str) -> int:
        if jid not in memo:
            needs = jobs[jid].get('needs') or []
            memo[jid] = 1 + max((nivel(n) for n in ([needs] if isinstance(needs, str) else needs)), default=0)
        return memo[jid]

    return {jid: nivel(jid) for jid in jobs}


def comentarios_de_jobs(texto: str) -> dict[str, str]:
    """Por job: los comentarios pegados encima de su clave y los de dentro de su bloque."""
    lineas = texto.splitlines()
    inicio = next(i for i, linea in enumerate(lineas) if linea.rstrip() == 'jobs:')
    claves = [(i, m.group(1)) for i, linea in enumerate(lineas) if i > inicio
              and (m := re.match(r'^  ([A-Za-z0-9_-]+):\s*$', linea))]
    def arriba(i: int) -> int:  # primera línea del bloque de comentarios pegado encima de la clave
        while i - 1 > inicio and lineas[i - 1].startswith('  #'):
            i -= 1
        return i

    out = {}
    for n, (i, job_id) in enumerate(claves):
        # El bloque acaba donde empiezan los comentarios del job siguiente: esos son suyos, no de este.
        fin = arriba(claves[n + 1][0]) if n + 1 < len(claves) else len(lineas)
        out[job_id] = '\n'.join(linea for linea in lineas[arriba(i):fin] if linea.lstrip().startswith('#'))
    return out


def workflows_en_pr() -> set[str]:
    return {f.name for f in WORKFLOWS.glob('*.y*ml') if 'pull_request' in disparadores(workflow(f.name))}


class ArquitecturaDeCI(unittest.TestCase):
    """Contrato de la arquitectura de CI (ADR 0009). Lo ejecuta la copia de main contra los ficheros de la PR.

    Regla: cambio de política de CI en dos PR: 1) el test acepta antiguo y nuevo, 2) el cambio de workflow;
    ver ADR 0009.
    """

    def test_contratos_main_conserva_el_run_activo_y_coalesce_el_pendiente(self) -> None:
        # ADR 0009 punto 2: cancelar el activo deja main sin validar durante una ráfaga de fusiones.
        datos = workflow('main-contratos.yml')
        self.assertEqual(datos['concurrency']['group'], 'main-contratos')
        self.assertIs(datos['concurrency']['cancel-in-progress'], False)

    def test_ruleset_esperado_es_la_lista_del_fichero(self) -> None:
        esperado = json.loads((ROOT / 'config' / 'ruleset-esperado.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(esperado['required_status_checks']), sorted(config()['pr']['requeridos']),
                         'config/ruleset-esperado.json y pr.requeridos de config/checks-requeridos.json deben coincidir')

    def test_cada_obligatorio_lo_da_un_workflow_de_la_pr(self) -> None:
        cfg = config()['pr']
        for contexto in cfg['requeridos']:
            with self.subTest(contexto):
                self.assertTrue(any(da_contexto(w, contexto) for w in cfg['workflows']),
                                f'ningún workflow de pr.workflows da el check obligatorio «{contexto}»')

    def test_solo_corren_en_la_pr_los_workflows_del_fichero(self) -> None:
        cfg = config()
        permitidos = set(cfg['pr']['workflows']) | set(cfg['transicion']['workflows_pr_transitorios'])
        self.assertEqual(sorted(workflows_en_pr()), sorted(permitidos),
                         'workflows con pull_request distintos de pr.workflows + la transición (ADR 0005/0009)')

    def test_workflows_pr_exactos(self) -> None:
        # La copia de main juzga los ficheros de la PR: quitar workflows de la PR (llevar QA a main) siempre
        # se acepta; añadirlos no. Con la lista exacta, cada recorte bloqueaba su propia PR (#2741).
        en_pr = workflows_en_pr()
        self.assertEqual(en_pr, {'pr-marcadores.yml', 'required-merge-gate.yml'},
                         'solo los dos workflows de la puerta obligatoria escuchan pull_request (ADR 0009); '
                         'content-indexes y visual van a main y de noche')

    def test_la_transicion_no_mezcla_con_lo_definitivo(self) -> None:
        cfg = config()
        transitorios = set(cfg['transicion']['workflows_pr_transitorios'])
        self.assertFalse(transitorios & set(cfg['pr']['workflows']))
        self.assertTrue(transitorios <= set(cfg['postmerge']['workflows']),
                        'un workflow transitorio de la PR es QA pesada que ya corre en main')
        for contexto in cfg['transicion']['contextos_aun_en_el_ruleset']:
            with self.subTest(contexto):
                self.assertNotIn(contexto, cfg['pr']['requeridos'])
                self.assertTrue(any(da_contexto(w, contexto) for w in transitorios),
                                f'«{contexto}» sigue en el ruleset y ningún workflow transitorio lo da: bloquearía la PR')

    def test_la_qa_pesada_corre_en_main_coalescente_y_de_noche(self) -> None:
        for nombre in config()['postmerge']['workflows']:
            with self.subTest(nombre):
                datos = workflow(nombre)
                on = disparadores(datos)
                if 'push' in on:
                    # Estado (1): corre con cada push a main (compite por los runners con el despliegue).
                    self.assertEqual((on['push'] or {}).get('branches'), ['main'])
                else:
                    # Estado (2) (ADR 0004, corte 23/12): la lanza main-qa tras cada «Deploy Pages» en verde.
                    self.assertTrue(lanzada_tras_desplegar(nombre),
                                    'sin push a main, la lanza main-qa tras desplegar (config/qa-main.json). ' + DOS_PR)
                    self.assertIn('workflow_dispatch', on, 'main-qa la lanza con workflow_dispatch')
                self.assertIn('schedule', on, 'sin schedule no hay pasada nocturna')
                grupo = datos['concurrency']['group']
                self.assertIn("'main'", grupo, 'main comparte un grupo: un activo y un pendiente (el último commit)')
                self.assertIn("'noche'", grupo)
                cancelar = datos['concurrency'].get('cancel-in-progress', False)
                if 'pull_request' in on:
                    # Estado (a): la QA pesada aún corre también en la PR; solo la PR cancela el run en curso.
                    self.assertIn("github.event_name == 'pull_request'", str(cancelar),
                                  'con pull_request, solo la PR cancela el run en curso; main y la noche no se '
                                  'cancelan. ' + DOS_PR)
                else:
                    # Estado (b) (#2426): sin PR; main y la noche coalescen sin cancelar el run activo.
                    self.assertNotIn('pull_request', grupo, 'sin pull_request el grupo no la menciona. ' + DOS_PR)
                    self.assertIs(cancelar, False,
                                  'sin pull_request, cancel-in-progress es false o no está: main y la noche '
                                  'coalescen. ' + DOS_PR)

    def test_la_qa_tras_desplegar_no_escucha_push_y_coalesce(self) -> None:
        """Con config/qa-main.json (ADR 0004, corte 23/12), su inventario no escucha push (el despliegue entra
        primero), lo lanza main-qa tras «Deploy Pages» y coalesce sin cancelar el run activo."""
        inventario = qa_tras_desplegar()
        if not inventario:
            self.skipTest('aún sin config/qa-main.json: la QA de main corre con push')
        orq = disparadores(workflow('main-qa.yml'))
        self.assertNotIn('push', orq)
        self.assertEqual((orq.get('workflow_run') or {}).get('workflows'), ['Deploy Pages'])
        self.assertEqual((orq.get('workflow_run') or {}).get('branches'), ['main'])
        for nombre in inventario:
            with self.subTest(nombre):
                datos = workflow(nombre)
                on = disparadores(datos)
                self.assertNotIn('push', on, 'la QA de la web no compite con el despliegue por los runners')
                self.assertIn('workflow_dispatch', on)
                conc = datos.get('concurrency') or {}
                self.assertIn("'main'", str(conc.get('group')), 'un activo y un pendiente por workflow')
                self.assertIs(conc.get('cancel-in-progress', False), False,
                              'en una ráfaga de despliegues, cancelar dejaría la QA sin terminar nunca')

    def test_ningun_obligatorio_es_qa_pesada_salvo_transicion(self) -> None:
        cfg = config()
        for nombre in cfg['postmerge']['workflows']:
            for contexto in cfg['pr']['requeridos']:
                self.assertFalse(da_contexto(nombre, contexto), f'«{contexto}» es QA pesada y no puede ser obligatorio')

    def test_ci_plan_no_corre_la_qa_pesada_en_la_pr(self) -> None:
        suites = set(config()['pr']['suites_ci_plan'])
        self.assertFalse(suites & SUITES_PESADAS, 'Pa11y, Lighthouse, reflow, visual e índices corren en main y de noche (ADR 0009)')

    def test_presupuesto_de_jobs_de_la_pr(self) -> None:
        cfg = config()['pr']
        jobs = sum(len(workflow(w).get('jobs') or {}) for w in cfg['workflows'])
        self.assertLessEqual(jobs, cfg['presupuesto_jobs'],
                             f'{jobs} jobs declarados en la PR; presupuesto {cfg["presupuesto_jobs"]} (ADR 0009). '
                             'Más jobs = más cola de runners para todas las PR: mueve algo a main o a la noche')

    def test_la_puerta_no_pasa_del_tope_de_jobs_ni_de_niveles(self) -> None:
        """17/12 (#2418): la espera de runner de los niveles en serie de la puerta es la causa nº 1 del tiempo de fusión
        (1.888 min/día). Cada job es una espera de cola; cada nivel, otra en serie."""
        tope = config()['pr']['puerta']
        jobs = workflow('required-merge-gate.yml')['jobs']
        self.assertLessEqual(len(jobs), tope['tope_jobs'],
                             f'{len(jobs)} jobs en la puerta; tope {tope["tope_jobs"]}. Un job corto va dentro del que '
                             'lo precede (.ci/puerta-jobs-cortos-2026-12-17.md)')
        self.assertLessEqual(max(niveles_de(jobs).values()), tope['tope_niveles'],
                             f'niveles de la puerta: {niveles_de(jobs)}; tope {tope["tope_niveles"]}')

    def test_ningun_job_corto_de_la_puerta_sin_justificar(self) -> None:
        puerta = config()['pr']['puerta']
        jobs = workflow('required-merge-gate.yml')['jobs']
        p50 = puerta['p50_s']
        self.assertEqual(set(p50), set(jobs), 'cada job de la puerta lleva su p50 (medido con scripts/puerta_jobs.py '
                                              'o estimado) en config/checks-requeridos.json, y solo los que existen')
        comentarios = comentarios_de_jobs((WORKFLOWS / 'required-merge-gate.yml').read_text(encoding='utf-8'))
        for job_id, dato in p50.items():
            if dato['s'] < puerta['corto_s']:
                with self.subTest(job_id):
                    self.assertRegex(comentarios.get(job_id, ''), r'#\s*corto:\s*\S',
                                     f'{job_id} dura {dato["s"]} s de p50 (< {puerta["corto_s"]}): fusiónalo en el job '
                                     'que lo precede o justifícalo con un comentario `# corto: <motivo>` encima')

    def test_el_slo_esta_en_el_pulso(self) -> None:
        slo = config()['slo']
        pulso = json.loads((ROOT / 'config' / 'pulso.json').read_text(encoding='utf-8'))
        mide = [c for c in pulso['comprobaciones'] if 'slo_ci' in c]
        self.assertEqual(len(mide), 1, 'la métrica diaria del SLO de CI debe estar en config/pulso.json')
        self.assertEqual((mide[0]['p50_min'], mide[0]['p90_min'], mide[0]['dias']),
                         (slo['p50_min'], slo['p90_min'], slo['dias']))



class ContratoJobsCortos(unittest.TestCase):
    """El detector de comentarios no se deja engañar por el del job vecino."""
    YAML = """jobs:
  # corto: motivo
  a:
    name: A
  # otro comentario
  b:
    needs: a
    steps:
      - run: echo  # sin marca
  # corto: el de c, no el de b
  c:
    needs: [a, b]
"""

    def test_comentario_pegado_encima_cuenta_y_el_ajeno_no(self) -> None:
        com = comentarios_de_jobs(self.YAML)
        self.assertRegex(com['a'], r'#\s*corto:\s*\S')
        self.assertNotRegex(com['b'], r'#\s*corto:')
        self.assertRegex(com['c'], r'#\s*corto:\s*\S')

    def test_niveles_por_needs(self) -> None:
        self.assertEqual(niveles_de(yaml.safe_load(self.YAML)['jobs']), {'a': 1, 'b': 2, 'c': 3})

if __name__ == '__main__':
    unittest.main()
