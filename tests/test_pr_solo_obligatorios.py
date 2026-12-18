"""ADR 0005: en pull_request solo corren los workflows con checks obligatorios del ruleset.

Cualquier otro workflow en la PR ocupa runners del cupo de 20 y retrasa la puerta sin poder frenar la fusión.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'
# ADR 0009: la lista vive en config/checks-requeridos.json (la QA pesada solo sigue aquí mientras el ruleset la exija).
_CONFIG = json.loads((ROOT / 'config' / 'checks-requeridos.json').read_text(encoding='utf-8'))
EN_LA_PR = set(_CONFIG['pr']['workflows']) | set(_CONFIG['transicion']['workflows_pr_transitorios'])


def disparadores(ruta: Path) -> dict:
    datos = yaml.safe_load(ruta.read_text(encoding='utf-8')) or {}
    on = datos.get(True, datos.get('on')) or {}
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return dict.fromkeys(on)
    return on


class PrSoloObligatorios(unittest.TestCase):
    def test_solo_los_obligatorios_corren_en_la_pr(self) -> None:
        sobran = sorted(f.name for f in WORKFLOWS.glob('*.y*ml')
                        if f.name not in EN_LA_PR and 'pull_request' in disparadores(f))
        self.assertEqual(sobran, [], 'workflow no obligatorio en pull_request (ADR 0005): pásalo a push a main '
                                     'o añádelo al ruleset y a EN_LA_PR')

    def test_los_obligatorios_siguen_en_la_pr(self) -> None:
        faltan = sorted(n for n in EN_LA_PR if 'pull_request' not in disparadores(WORKFLOWS / n))
        self.assertEqual(faltan, [], 'un check obligatorio sin pull_request deja la PR bloqueada para siempre')


if __name__ == '__main__':
    unittest.main()
