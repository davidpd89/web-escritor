"""ADR 0009: la arquitectura de CI sale de UN fichero (config/checks-requeridos.json) y los demás lo siguen.

- Los checks obligatorios del ruleset esperado, los workflows con `pull_request` y los que corren tras fusionar
  coinciden con ese fichero; si no, este contrato falla.
- La puerta de la PR tiene un presupuesto de jobs; la QA pesada vive en main (coalescente) y de noche.
- La métrica diaria (pulso) lleva el SLO del fichero.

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
SUITES_PESADAS = {'pa11y', 'lighthouse', 'reflow'}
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


def da_contexto(nombre: str, contexto: str) -> bool:
    return any(p.match(contexto) for p in contextos(nombre))


def workflows_en_pr() -> set[str]:
    return {f.name for f in WORKFLOWS.glob('*.y*ml') if 'pull_request' in disparadores(workflow(f.name))}


class ArquitecturaDeCI(unittest.TestCase):
    """Contrato de la arquitectura de CI (ADR 0009). Lo ejecuta la copia de main contra los ficheros de la PR.

    Regla: cambio de política de CI en dos PR: 1) el test acepta antiguo y nuevo, 2) el cambio de workflow;
    ver ADR 0009.
    """

    def test_job_final_no_falla_al_cancelar(self) -> None:
        for nombre in workflows_en_pr():
            jobs = workflow(nombre).get('jobs') or {}
            for job_id, job in jobs.items():
                if not job.get('needs'):
                    continue
                condicion = re.sub(r'\s+', '', str(job.get('if', '')))
                with self.subTest(workflow=nombre, job=job_id):
                    self.assertFalse('always()' in condicion and '!cancelled()' not in condicion,
                                     'Un agregador de PR debe omitir el run cancelado: usa !cancelled()')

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
                self.assertIn('push', on, 'sin push a main no corre tras fusionar')
                self.assertEqual((on['push'] or {}).get('branches'), ['main'])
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

    def test_ningun_obligatorio_es_qa_pesada_salvo_transicion(self) -> None:
        cfg = config()
        for nombre in cfg['postmerge']['workflows']:
            for contexto in cfg['pr']['requeridos']:
                self.assertFalse(da_contexto(nombre, contexto), f'«{contexto}» es QA pesada y no puede ser obligatorio')

    def test_ci_plan_no_corre_la_qa_pesada_en_la_pr(self) -> None:
        suites = set(config()['pr']['suites_ci_plan'])
        self.assertFalse(suites & SUITES_PESADAS, 'Pa11y, Lighthouse y reflow corren en main y de noche (ADR 0009)')

    def test_presupuesto_de_jobs_de_la_pr(self) -> None:
        cfg = config()['pr']
        jobs = sum(len(workflow(w).get('jobs') or {}) for w in cfg['workflows'])
        self.assertLessEqual(jobs, cfg['presupuesto_jobs'],
                             f'{jobs} jobs declarados en la PR; presupuesto {cfg["presupuesto_jobs"]} (ADR 0009). '
                             'Más jobs = más cola de runners para todas las PR: mueve algo a main o a la noche')

    def test_el_slo_esta_en_el_pulso(self) -> None:
        slo = config()['slo']
        pulso = json.loads((ROOT / 'config' / 'pulso.json').read_text(encoding='utf-8'))
        mide = [c for c in pulso['comprobaciones'] if 'slo_ci' in c]
        self.assertEqual(len(mide), 1, 'la métrica diaria del SLO de CI debe estar en config/pulso.json')
        self.assertEqual((mide[0]['p50_min'], mide[0]['p90_min'], mide[0]['dias']),
                         (slo['p50_min'], slo['p90_min'], slo['dias']))


if __name__ == '__main__':
    unittest.main()
