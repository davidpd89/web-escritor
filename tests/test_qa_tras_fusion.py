"""ADR 0005 (sustituye en la PR al ADR 0003): un QA no obligatorio no corre en la PR; se comprueba tras fusionar.

08/12: una PR amplia (#1936) lanzaba 135 jobs no obligatorios frente a 14 obligatorios; 10/12: aun con el ADR 0003,
#2074 lanzaba 19 workflows y la puerta esperaba 17 min en cola. Ahora en la PR corren solo los que dan checks
obligatorios (tests/test_pr_solo_obligatorios.py); el resto corre en main (desde el 23/12 lo lanza main-qa tras cada «Deploy Pages»
en verde, config/qa-main.json; antes, con `push`), y la vigilancia de main (el autorreparador nocturno, por la marca
MARCA_QA_MAIN) repara su rojo.
"""
from pathlib import Path
import json
import re

import yaml

RAIZ = Path(__file__).resolve().parents[1]
OBLIGATORIOS = {'required-merge-gate.yml', 'lighthouse-ci.yml', 'pa11y-baseline.yml', 'sitewide-reflow-qa.yml',
                'visual-regression-qa.yml', 'content-index-check.yml', 'pr-marcadores.yml'}
# Sin push a main por diseño (los relanza otro disparador); sin entradas muertas.
PENDIENTES = {
    'postdeploy-deep-audit.yml': 'tras el despliegue (workflow_run)',
}


# Corren en main pero no son QA vigilado por la marca: tienen su propia vigilancia o son despliegue/generación.
NO_VIGILADOS = {'deploy-pages.yml', 'generados-main.yml', 'main-contratos.yml', 'postdeploy-deep-audit.yml'}


def tras_desplegar():
    """QA que main-qa lanza tras cada despliegue en verde (ADR 0004, corte 23/12)."""
    return set(json.loads((RAIZ / 'config/qa-main.json').read_text(encoding='utf-8'))['workflows'])


def vigilados():
    """QA no obligatorio que corre en main: su rojo lo repara el autorreparador por la marca."""
    lanzadas = tras_desplegar()
    return [f for f, on in candidatos() if ('push' in on or f.name in lanzadas) and f.name not in NO_VIGILADOS]


def disparadores(f):
    wf = yaml.safe_load(f.read_text(encoding='utf-8'))
    on = wf.get(True) or wf.get('on') or {}
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return dict.fromkeys(on)
    return on


def candidatos():
    """QA de navegador o sobre generados que no da check obligatorio."""
    for f in sorted((RAIZ / '.github/workflows').glob('*.yml')):
        if f.name in OBLIGATORIOS or not re.search(r'playwright|materializar', f.read_text(encoding='utf-8')):
            continue
        yield f, disparadores(f)


def test_ningun_qa_no_obligatorio_en_la_pr():
    en_pr = [f.name for f, on in candidatos() if 'pull_request' in on or 'pull_request_target' in on]
    assert en_pr == []


def test_lo_compartido_se_comprueba_tras_fusionar():
    sin_main, lanzadas = [], tras_desplegar()
    for f, on in candidatos():
        if f.name in PENDIENTES:
            continue
        if f.name in lanzadas:
            # La lanza main-qa tras desplegar: sin push (no compite con el despliegue) y con workflow_dispatch.
            if 'push' in on or 'workflow_dispatch' not in on:
                sin_main.append(f.name)
        elif 'push' not in on:
            continue  # programados o a mano por diseño
        elif ((on.get('push') or {}).get('branches') or ['main']) != ['main']:
            sin_main.append(f.name)
    assert sin_main == []


def test_sin_pendientes_muertos():
    vivos = {f.name for f, _ in candidatos()}
    assert set(PENDIENTES) - vivos == set()


if __name__ == '__main__':
    for nombre, fn in list(globals().items()):
        if nombre.startswith('test_'):
            fn()
    print('ok')
