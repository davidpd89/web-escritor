"""StaleMerge del radar: el publicador sale con 75 y el workflow se relanza desde main sin esperar al siguiente cron.

04/12: la cola fusionó durante la CI del radar (run 47272756287), cayó en StaleMerge y entre crons pasaban horas; las
cuatro cargas de la noche fallaron por «radar public output is stale»."""
import importlib.util
import sys
import unittest
import unittest.mock
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/publish-radar-refresh.py'


class StaleRelanzaTest(unittest.TestCase):
    def test_el_publicador_sale_con_75_ante_stale_merge(self):
        spec = importlib.util.spec_from_file_location('prr_mod', SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.STALE_EXIT_CODE, 75)

        def falla(*_a, **_k):
            raise mod.StaleMerge('main cambió')
        with unittest.mock.patch.object(sys, 'argv', ['x', '--branch', 'automation/radar-clock-2026-12-04-1']), \
                unittest.mock.patch.dict(sys.modules), \
                unittest.mock.patch('publication_stub', create=True) if False else unittest.mock.patch.object(
                    mod, 'run', falla):
            src = SCRIPT.read_text(encoding='utf-8')
            bloque = src[src.index("if __name__ == '__main__':"):].replace("if __name__ == '__main__':", 'if True:')
            with self.assertRaises(SystemExit) as salida:
                exec(compile(bloque, str(SCRIPT), 'exec'), mod.__dict__)
        self.assertEqual(salida.exception.code, 75)

    def test_el_workflow_relanza_con_75_y_tiene_tope(self):
        wf = yaml.safe_load((ROOT / '.github/workflows/radar-clock-refresh.yml').read_text(encoding='utf-8'))
        self.assertIn('workflow_dispatch', wf[True] if True in wf else wf['on'])
        paso = next(s['run'] for s in wf['jobs']['refresh']['steps']
                    if 'publish-radar-refresh.py' in (s.get('run') or ''))
        self.assertIn('|| rc=$?', paso)
        self.assertIn('"$rc" -eq 75', paso)
        self.assertIn('gh workflow run radar-clock-refresh.yml', paso)
        self.assertIn('-lt 4', paso)
        self.assertTrue(paso.rstrip().endswith('exit "$rc"'))


if __name__ == '__main__':
    unittest.main()
