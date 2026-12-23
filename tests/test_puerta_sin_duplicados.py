"""La puerta no se apoya en content-index-check para cubrir nada en la PR.

Hasta el 23/12 content-index-check era obligatorio en todas las PR y la puerta saltaba en pull_request cinco comandos
que él repetía (duplicidades de CI, 06/12). Desde que corre tras fusionar (ADR 0009, decisión de David del 23/12),
saltarlos dejaría esos chequeos fuera de la PR: la puerta los vuelve a ejecutar (segundos, sin jobs nuevos).
"""
import json
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows'
SALTO_PR = "github.event_name != 'pull_request'"
BARATOS = ('python scripts/build-site-shell.py --check', 'python scripts/check-public-html-safety.py',
           'python scripts/build-sitemap.py --check', 'python scripts/check-breadcrumb-parity.py',
           'python scripts/build-public-dist.py --check-assetsignore')


def _datos(nombre):
    return yaml.safe_load((WF / nombre).read_text(encoding='utf-8'))


def _pasos(nombre):
    return [paso for job in _datos(nombre)['jobs'].values() for paso in job.get('steps', [])]


class TestPuertaSinDuplicados(unittest.TestCase):
    def test_la_puerta_no_salta_en_pr_lo_que_hace_content_index(self):
        indice = {str(p.get('run', '')).strip() for p in _pasos('content-index-check.yml')}
        saltados = [p['run'].strip() for p in _pasos('required-merge-gate.yml')
                    if SALTO_PR in str(p.get('if', '')) and 'run' in p]
        self.assertEqual([c for c in saltados if c in indice], [],
                         'content-index-check ya no corre en la PR: la puerta no puede saltar sus comandos')

    def test_los_chequeos_baratos_corren_en_la_puerta(self):
        puerta = {str(p.get('run', '')).strip(): p for p in _pasos('required-merge-gate.yml')}
        for comando in BARATOS:
            with self.subTest(comando=comando):
                self.assertIn(comando, puerta)
                self.assertNotIn('pull_request', str(puerta[comando].get('if', '')))

    def test_content_index_no_corre_en_la_pr(self):
        disparo = _datos('content-index-check.yml').get('on', _datos('content-index-check.yml').get(True))
        self.assertNotIn('pull_request', disparo)
        # ADR 0004 (corte 23/12): sin push; la lanza main-qa tras cada despliegue en verde, sin filtro de rutas.
        self.assertNotIn('push', disparo)
        self.assertIn('workflow_dispatch', disparo)
        inventario = json.loads((ROOT / 'config' / 'qa-main.json').read_text(encoding='utf-8'))['workflows']
        self.assertEqual(inventario['content-index-check.yml']['paths'], ['**'])


if __name__ == '__main__':
    unittest.main()
