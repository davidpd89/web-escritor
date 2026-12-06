"""La puerta no repite en PR lo que content-index-check ya ejecuta, pero tampoco pierde cobertura.

Duplicidades de CI (06/12, auditoría Copilot + GPT): cinco comandos corrían a la vez en required-merge-gate y en
content-index-check, los dos obligatorios en todas las PR. La puerta los salta en pull_request; este contrato
exige que cada paso saltado exista con el mismo comando en content-index-check, sin condición de grupo ajena a la
matriz y después de «Materializar generados» (el mismo árbol que veía la puerta).
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows'
SALTO_PR = "github.event_name != 'pull_request'"


def _pasos(nombre):
    datos = yaml.safe_load((WF / nombre).read_text(encoding='utf-8'))
    return [paso for job in datos['jobs'].values() for paso in job.get('steps', [])]


class TestPuertaSinDuplicados(unittest.TestCase):
    def test_lo_que_la_puerta_salta_en_pr_lo_ejecuta_content_index(self):
        saltados = [p['run'].strip() for p in _pasos('required-merge-gate.yml')
                    if SALTO_PR in str(p.get('if', '')) and 'run' in p]
        self.assertTrue(saltados, 'la puerta ya no salta nada en PR: borrar este contrato o revisar la condición')
        indice = _pasos('content-index-check.yml')
        materializar = next(i for i, p in enumerate(indice) if p.get('uses') == './.github/actions/materializar')
        for comando in saltados:
            with self.subTest(comando=comando):
                pos = [i for i, p in enumerate(indice) if str(p.get('run', '')).strip() == comando]
                self.assertEqual(len(pos), 1, f'{comando}: content-index-check no lo ejecuta (o lo repite)')
                self.assertGreater(pos[0], materializar, f'{comando}: debe ir tras «Materializar generados»')
                cond = str(indice[pos[0]].get('if', ''))
                self.assertTrue(not cond or re.fullmatch(r"matrix\.grupo == '\w+'", cond),
                                f'{comando}: condición {cond!r} podría saltarlo en una PR')

    def test_content_index_corre_en_todas_las_pr(self):
        datos = yaml.safe_load((WF / 'content-index-check.yml').read_text(encoding='utf-8'))
        disparo = datos.get('on', datos.get(True))
        self.assertIn('pull_request', disparo)
        self.assertFalse(isinstance(disparo['pull_request'], dict) and
                         {'paths', 'paths-ignore'} & set(disparo['pull_request']),
                         'content-index-check filtra rutas: la puerta dejaría de cubrir lo que salta')


if __name__ == '__main__':
    unittest.main()
