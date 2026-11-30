"""Ningún revisor debe editar el cuerpo de la PR: la puerta se relanza con `edited` y pierde lo avanzado."""
import pathlib
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]


class CodeRabbitNoTocaElCuerpo(unittest.TestCase):
    def test_summary_goes_to_the_walkthrough_while_the_gate_listens_to_edited(self):
        gate = yaml.safe_load((ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8'))
        # YAML 1.1 lee la clave `on` como True.
        types = gate.get('on', gate.get(True))['pull_request']['types']
        if 'edited' not in types:
            self.skipTest('la puerta ya no se relanza al editar la PR')
        reviews = yaml.safe_load((ROOT / '.coderabbit.yaml').read_text(encoding='utf-8'))['reviews']
        self.assertIs(reviews.get('high_level_summary_in_walkthrough'), True)


if __name__ == '__main__':
    unittest.main()
