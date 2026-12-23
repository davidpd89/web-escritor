"""Checks obligatorios del ruleset: siempre dan resultado y se saltan solos si la PR no les afecta.

Un `paths:` en `on.pull_request` deja el check en «Expected» para siempre en una PR que no toca
esas rutas y bloquea el merge. Por eso el trigger no filtra y un paso decide si hay que medir.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
GATED = ['pa11y-baseline.yml', 'lighthouse-ci.yml']
ALWAYS = GATED + ['sitewide-reflow-qa.yml', 'visual-regression-qa.yml', 'required-merge-gate.yml']
# ADR 0010: la QA pesada sale de pull_request y corre tras fusionar (push a main). Lista explicita:
# añadir aqui un workflow exige decisión de ADR; el resto sigue obligado a tener pull_request sin paths.
POST_FUSION = ['pa11y-baseline.yml', 'lighthouse-ci.yml', 'sitewide-reflow-qa.yml',
               'visual-regression-qa.yml']  # 23/12: visual, decisión de David (ADR 0009)

errors = []
for name in ALWAYS:
    text = (ROOT / '.github/workflows' / name).read_text(encoding='utf-8')
    block = re.search(r'^  pull_request:\n((?:    .*\n|\s*\n)*)', text, re.M)
    if name in POST_FUSION:
        if re.search(r'^  pull_request:', text, re.M):
            errors.append(f'{name}: ADR 0010 lo mueve a post-fusión pero sigue con trigger pull_request')
        # ADR 0004 (corte 23/12): sin push, la lanza main-qa tras cada «Deploy Pages» en verde (config/qa-main.json).
        tras_desplegar = name in json.loads((ROOT / 'config/qa-main.json').read_text(encoding='utf-8'))['workflows']
        if not tras_desplegar and not re.search(r'^  push:\s+branches: \[main\]', text, re.M):
            errors.append(f'{name}: ADR 0010 exige trigger push a main o lanzarla tras desplegar (post-fusión)')
    elif not block:
        errors.append(f'{name}: sin trigger pull_request')
    elif re.search(r'^\s+paths(-ignore)?:', block.group(1), re.M):
        errors.append(f'{name}: pull_request filtra por rutas y el check obligatorio quedaría en Expected')
for name in GATED:
    text = (ROOT / '.github/workflows' / name).read_text(encoding='utf-8')
    # La decisión puede tomarse en el mismo job o en un job `plan` previo que fija la matriz (r23, 02/12).
    salta = ("steps.changes.outputs.relevant == 'true'" in text or "needs.plan.outputs.relevant == 'true'" in text)
    if 'id: changes' not in text or not salta:
        errors.append(f'{name}: falta el paso que salta la medición en PR sin cambios relevantes')
    if 'fetch-depth: 0' not in text:
        errors.append(f'{name}: el diff con la base necesita fetch-depth: 0')

if errors:
    print('\n'.join(errors))
    sys.exit(1)
print('PASS checks obligatorios: sin filtro de rutas y con salto por cambios relevantes')
