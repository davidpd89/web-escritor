"""Un rojo de un run ya sustituido por otro del mismo workflow no cuenta (15/12, #2323).

Tras `gh pr ready` el agregador del run nuevo no existe hasta el final; el rojo del run viejo daba la PR por roja en
esperar_requeridos y el controlador de fusión la habría apartado. Si estos tests caen, la cola vuelve a apartar PR
sanas cada vez que se relanza un workflow.
"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _carga(nombre):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / f'scripts/{nombre}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cv = _carga('checks_vigentes')
cola = _carga('cola_fusiones')
er = _carga('esperar_requeridos')
U = 'https://github.com/o/r/actions/runs/{}/job/1'


def rollup(run, nombre, conclusion, flujo='Required merge gate', inicio='1'):
    return {'name': nombre, 'status': 'COMPLETED', 'conclusion': conclusion, 'detailsUrl': U.format(run),
            'workflowName': flujo, 'startedAt': inicio}


def test_rojo_viejo_con_run_nuevo_en_marcha_es_pendiente_en_la_cola():
    checks = [rollup(100, 'Required merge gate', 'FAILURE'), rollup(100, 'Comprobaciones previas', 'FAILURE'),
              rollup(200, 'Comprobaciones previas', 'SUCCESS', inicio='2')]
    assert cola.estado_checks(checks, {'Required merge gate'}) == 'pendiente Required merge gate'


def test_el_rojo_del_run_nuevo_si_cuenta():
    checks = [rollup(100, 'Required merge gate', 'SUCCESS'), rollup(200, 'Required merge gate', 'FAILURE', inicio='2')]
    assert cola.estado_checks(checks, {'Required merge gate'}) == 'roja Required merge gate=FAILURE'


def test_verde_viejo_se_conserva():
    """Pasó sobre la misma cabeza: no se queda pendiente para siempre si el run nuevo no repite ese job."""
    checks = [rollup(100, 'Required merge gate', 'SUCCESS'), rollup(200, 'otro', 'SUCCESS', inicio='2')]
    assert cola.estado_checks(checks, {'Required merge gate'}) == 'verde'


def test_otro_workflow_no_sustituye():
    checks = [rollup(100, 'reflow-sitewide', 'FAILURE', flujo='Sitewide Reflow QA'),
              rollup(200, 'Comprobaciones previas', 'SUCCESS')]
    assert cola.estado_checks(checks, {'reflow-sitewide'}) == 'roja reflow-sitewide=FAILURE'


def test_sin_enlace_ni_workflow_se_deja():
    checks = [{'context': 'B', 'state': 'FAILURE'}]
    assert cv.vigentes(checks) == checks


def test_esperar_requeridos_usa_la_misma_regla(monkeypatch):
    checks = [{'name': 'reflow-sitewide', 'bucket': 'fail', 'link': U.format(100), 'workflow': 'Sitewide Reflow QA'},
              {'name': 'reflow-shard (1)', 'bucket': 'pending', 'link': U.format(200), 'workflow': 'Sitewide Reflow QA'}]
    monkeypatch.setattr(er, '_checks', lambda pr: json.dumps(checks))
    assert er.estado(1, {'reflow-sitewide'}) == ([], ['reflow-sitewide'])


def test_esperar_requeridos_pide_enlace_y_workflow():
    texto = (ROOT / 'scripts/esperar_requeridos.py').read_text(encoding='utf-8')
    assert "'name,bucket,link,workflow'" in texto
