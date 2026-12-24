"""t16 (24/12): la medida semanal del método debe caber en su job y no agotar el cupo de la API.

Con `--jobs` consumo_actions.py hace una llamada por run; en 7 días son miles y el GITHUB_TOKEN tiene 1.000 por hora:
el job se cancelaba a los 20 min (runs 49419031964 y 50811709462). El listado de runs pagina de 100 en 100.
"""
import re
from pathlib import Path

import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/metodo-semanal.yml'
sys.path.insert(0, str(ROOT / 'scripts'))


def _ordenes():
    return [l for l in WORKFLOW.read_text(encoding='utf-8').splitlines() if 'consumo_actions.py' in l and 'run:' in l]


def test_la_medida_semanal_no_pide_jobs_por_run():
    ordenes = _ordenes()
    assert ordenes, 'metodo-semanal.yml ya no llama a consumo_actions.py'
    for orden in ordenes:
        dias = int((re.search(r'--dias\s+(\d+)', orden) or [0, 7])[1])
        if dias > 1:
            assert '--jobs' not in orden and '--cancelados' not in orden, orden


def test_sin_jobs_solo_se_pagina_el_listado(monkeypatch):
    import consumo_actions as ca
    llamadas = []
    ahora = ca.dt.datetime.now(ca.dt.timezone.utc)

    def api(ruta):
        llamadas.append(ruta)
        assert '/jobs' not in ruta, 'una llamada por run: no cabe en el cupo'
        pagina = int(re.search(r'page=(\d+)', ruta)[1])
        hora = ahora - ca.dt.timedelta(hours=pagina * 20)
        n = 100 if pagina < 10 else 3
        return {'workflow_runs': [{'id': pagina * 1000 + i, 'created_at': hora.isoformat().replace('+00:00', 'Z'),
                                   'run_started_at': hora.isoformat().replace('+00:00', 'Z'),
                                   'updated_at': hora.isoformat().replace('+00:00', 'Z'), 'status': 'completed',
                                   'conclusion': 'success', 'name': 'x', 'event': 'push', 'path': '.github/workflows/x.yml',
                                   'head_branch': 'main', 'run_attempt': 1} for i in range(n)]}
    monkeypatch.setattr(ca, '_gh', api)
    original = ca.runs_desde
    monkeypatch.setattr(ca, 'runs_desde', lambda desde: original(desde, api=api))
    monkeypatch.setattr(ca, 'jobs_de', lambda run_id: pytest.fail('una llamada por run: no cabe en el cupo'))
    assert ca.main(['--dias', '7']) == 0
    assert len(llamadas) <= 10

