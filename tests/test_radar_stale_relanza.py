"""StaleMerge del radar: el publicador (que usa la carga de libros) sale con 75 ante un main que avanzó.

El workflow del radar ya no lo usa (17/12: abre la PR, activa el auto-merge y termina); antes se relanzaba con 75.

04/12: la cola fusionó durante la CI del radar (run 47272756287), cayó en StaleMerge y entre crons pasaban horas; las
cuatro cargas de la noche fallaron por «radar public output is stale»."""
import importlib.util
import sys
import unittest
import unittest.mock
from pathlib import Path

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
                unittest.mock.patch.object(mod, 'run', falla):
            src = SCRIPT.read_text(encoding='utf-8')
            bloque = src[src.index("if __name__ == '__main__':"):].replace("if __name__ == '__main__':", 'if True:')
            with self.assertRaises(SystemExit) as salida:
                exec(compile(bloque, str(SCRIPT), 'exec'), mod.__dict__)
        self.assertEqual(salida.exception.code, 75)

    def test_el_workflow_ya_no_espera_la_ci_asi_que_no_hay_stale_que_relanzar(self):
        # Sin espera de CI no hay StaleMerge dentro del job: si main avanza, la PR abierta la actualiza el controlador
        # de fusión y, si no, la sustituye la siguiente regeneración (radar_pr_guard). Ver test_radar_abrir_pr.py.
        texto = (ROOT / '.github/workflows/radar-clock-refresh.yml').read_text(encoding='utf-8')
        self.assertNotIn('publish-radar-refresh.py', texto)
        self.assertNotIn('rc=$?', texto)
        self.assertNotIn('gh workflow run radar-clock-refresh.yml', texto)


if __name__ == '__main__':
    unittest.main()
