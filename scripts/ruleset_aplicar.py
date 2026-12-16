#!/usr/bin/env python3
"""Aplica al ruleset de main los checks obligatorios de config/ruleset-esperado.json (ADR 0009).

Una sola fuente: el fichero esperado (que tests/test_ci_arquitectura.py compara con config/checks-requeridos.json).
Sin `--aplicar` solo enseña el cambio. Se ejecuta DESPUÉS de fusionar la PR que cambia los workflows, nunca antes:
con el ruleset nuevo y los workflows viejos, una PR se quedaría esperando un contexto que ya no existe.

    python scripts/ruleset_aplicar.py                    # diferencia
    python scripts/ruleset_aplicar.py --aplicar --guardar .ci/ruleset-aplicado-2026-12-16.json
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESPERADO = ROOT / 'config' / 'ruleset-esperado.json'


def gh(*args: str, entrada: str | None = None) -> dict | list:
    r = subprocess.run(['gh', 'api', *args], input=entrada, capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        raise SystemExit(f'gh api {" ".join(args)}: {r.stderr.strip()[:300]}')
    return json.loads(r.stdout)


def nuevo_cuerpo(ruleset: dict, esperado: dict) -> dict:
    """Cuerpo del PUT: el ruleset actual con los checks (y strict) de `esperado`; conserva el resto de reglas."""
    cuerpo = {k: copy.deepcopy(ruleset[k]) for k in ('name', 'target', 'enforcement', 'conditions', 'bypass_actors', 'rules')
              if k in ruleset}
    for regla in cuerpo['rules']:
        if regla['type'] != 'required_status_checks':
            continue
        params = regla['parameters']
        previos = {c['context']: c for c in params['required_status_checks']}
        params['required_status_checks'] = [previos.get(c, {'context': c}) for c in esperado['required_status_checks']]
        params['strict_required_status_checks_policy'] = bool(esperado['strict_required_status_checks_policy'])
    return cuerpo


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--guardar', default='')
    a = ap.parse_args()
    repo = subprocess.run(['gh', 'repo', 'view', '--json', 'nameWithOwner', '-q', '.nameWithOwner'],
                          capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()
    esperado = json.loads(ESPERADO.read_text(encoding='utf-8'))
    lista = gh(f'repos/{repo}/rulesets')
    main_rs = [r for r in lista if r['name'] == 'main-production-integrity']
    if len(main_rs) != 1:
        raise SystemExit(f'se esperaba un ruleset main-production-integrity y hay {len(main_rs)}')
    actual = gh(f'repos/{repo}/rulesets/{main_rs[0]["id"]}')
    cuerpo = nuevo_cuerpo(actual, esperado)
    antes = next(r['parameters'] for r in actual['rules'] if r['type'] == 'required_status_checks')
    despues = next(r['parameters'] for r in cuerpo['rules'] if r['type'] == 'required_status_checks')
    ca, cd = {c['context'] for c in antes['required_status_checks']}, {c['context'] for c in despues['required_status_checks']}
    print(f'quita: {sorted(ca - cd)}\nañade: {sorted(cd - ca)}\n'
          f'strict: {antes.get("strict_required_status_checks_policy")} -> {despues["strict_required_status_checks_policy"]}')
    if not a.aplicar:
        return 0
    nuevo = gh('-X', 'PUT', f'repos/{repo}/rulesets/{main_rs[0]["id"]}', '--input', '-', entrada=json.dumps(cuerpo))
    if a.guardar:
        Path(a.guardar).write_text(json.dumps(nuevo, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('ruleset aplicado')
    return 0


if __name__ == '__main__':
    sys.exit(main())
