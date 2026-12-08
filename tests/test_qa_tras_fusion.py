"""ADR 0003: un QA de navegador no obligatorio corre en la PR solo si cambia su propio test.

08/12: en una PR amplia (#1936) se lanzaban 135 jobs no obligatorios (292 min de runner) frente a 14 obligatorios
(73 min). Con 20 runners, lo obligatorio esperaba en cola detrás de lo que no decide la fusión. Los ficheros
compartidos (CSS/JS globales, builders, datos) se comprueban tras fusionar, con `push` a main.

Regla por forma: en todo workflow que monte navegador o generados y no dé un check obligatorio, cada ruta de
`pull_request.paths` es propia (qa/, tests/, .github/) y las rutas amplias van en `push`.
"""
from pathlib import Path
import re

import yaml

RAIZ = Path(__file__).resolve().parents[1]
# Workflows que dan los checks obligatorios del ruleset de main: corren completos en la PR.
OBLIGATORIOS = {'required-merge-gate.yml', 'lighthouse-ci.yml', 'pa11y-baseline.yml', 'sitewide-reflow-qa.yml',
                'visual-regression-qa.yml', 'content-index-check.yml', 'pro-resources-qa.yml', 'pr-marcadores.yml'}
PROPIAS = ('qa/', 'tests/', '.github/workflows/', '.github/actions/')
# Ya tenían push o workflow_run antes del ADR; se revisan en su fase (sin entradas muertas).
PENDIENTES = {
    'cuaderno-browser-qa.yml': 'push propio previo',
    'cuaderno-topics-browser-qa.yml': 'push propio previo',
    'navigation-roundtrip-audit.yml': 'push propio previo',
    'postdeploy-deep-audit.yml': 'tras el despliegue (workflow_run)',
    'reading-failure-resilience.yml': 'push propio previo',
}


def disparadores(f):
    wf = yaml.safe_load(f.read_text(encoding='utf-8'))
    return wf.get(True) or wf.get('on') or {}


def candidatos():
    for f in sorted((RAIZ / '.github/workflows').glob('*.yml')):
        if f.name in OBLIGATORIOS or not re.search(r'playwright|materializar', f.read_text(encoding='utf-8')):
            continue
        on = disparadores(f)
        if isinstance(on, dict) and isinstance(on.get('pull_request'), dict):
            yield f, on


def propia(p):
    return p.startswith(PROPIAS) or 'fixture' in p


def test_pr_solo_con_rutas_propias():
    malos = {}
    for f, on in candidatos():
        if f.name in PENDIENTES:
            continue
        ajenas = [p for p in on['pull_request'].get('paths') or ['(sin paths: toda PR)'] if not propia(p)]
        if ajenas:
            malos[f.name] = ajenas[:3]
    assert malos == {}, ('QA no obligatorio con rutas compartidas en pull_request: muévelas a push (ADR 0003) o, si '
                         'debe decidir la fusión, hazlo check obligatorio')


def test_lo_compartido_se_comprueba_tras_fusionar():
    sin_push = [f.name for f, on in candidatos() if f.name not in PENDIENTES
                and (on.get('push') or {}).get('branches') != ['main']]
    assert sin_push == []


def test_sin_pendientes_muertos():
    vivos = {f.name for f, _ in candidatos()}
    assert set(PENDIENTES) - vivos == set()
