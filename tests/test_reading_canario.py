"""Canario diurno de la carga (05/12): el ensayo de 20 peticiones sin páginas no reproducía las caídas globales de la
noche. `--canario` corre de día las altas reales de una muestra, la cuarentena, las páginas y los contratos con el código
de main, nunca publica, y si cae abre una issue `fallo` por causa para la reparadora."""
import importlib.util
import os
import subprocess
import sys
import unittest
import unittest.mock
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

spec = importlib.util.spec_from_file_location('refresh_canario', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

CONFIG = {'amazon_catalogo': {'enabled': True}}


class CanarioTest(unittest.TestCase):
    def correr(self, *, falla=None, actions=True):
        env = {'GITHUB_ACTIONS': 'true', 'GITHUB_STEP_SUMMARY': ''} if actions else {'GITHUB_STEP_SUMMARY': ''}
        p = unittest.mock.patch.object
        with unittest.mock.patch.dict(os.environ, env, clear=False), \
                p(refresh, 'read_json', return_value=CONFIG), \
                p(refresh, 'amazon_intake', return_value={'new_books': [{}, {}]}) as intake, \
                p(refresh, 'write_if_changed'), \
                p(refresh, 'preparar_lote', return_value=(set(), [], False, False)), \
                p(refresh, 'validar_lote', side_effect=falla, return_value=[]) as validar, \
                p(refresh, 'open_issue') as issue:
            if not actions:
                os.environ.pop('GITHUB_ACTIONS', None)
            if falla is None:
                refresh.canario()
            else:
                with self.assertRaises(type(falla)):
                    refresh.canario()
        return intake, validar, issue

    def test_en_verde_no_publica_ni_abre_issue(self):
        intake, validar, issue = self.correr()
        self.assertEqual(intake.call_args.args[1], False, 'el canario nunca publica')
        self.assertTrue(intake.call_args.kwargs['muestra'])
        validar.assert_called_once_with([], estricto=True)
        issue.assert_not_called()

    def test_un_fallo_abre_una_issue_por_causa_y_sigue_en_rojo(self):
        _, _, issue = self.correr(falla=RuntimeError('pagefind vacío\ndetalle'))
        titulo = issue.call_args.args[0]
        self.assertEqual(titulo, 'Canario de la carga: RuntimeError: pagefind vacío')

    def test_una_regla_rota_usa_su_firma(self):
        exc = refresh.ReglaRota.__new__(refresh.ReglaRota)
        exc.firma = 'regla:portada'
        self.assertEqual(refresh.firma_canario(exc), 'regla:portada')

    def validar_con_codigo_roto(self, estricto):
        """Tests de código que fallan sin nombrar libro ni encontrarlo por bisección (código de main roto)."""
        import contextlib
        p = unittest.mock.patch.object
        rotos = [{'test': 'tests/test_x.py::roto'}]
        with contextlib.ExitStack() as pila:
            for objetivo, nombre, valor in (
                    (refresh, 'exigir_tiempo', None), (refresh.materializar, 'construir', None),
                    (refresh.materializar, 'comprobar', None), (refresh, 'data_contract_failures', []),
                    (refresh, 'code_contract_failures', rotos), (refresh.biseccion_carga, 'ids_solo', []),
                    (refresh.reading_quarantine, 'split_flagged', ([], rotos)), (refresh, 'bisect_unattributed', []),
                    (refresh.catalogue_store, 'load', {})):
                pila.enter_context(p(objetivo, nombre, return_value=valor))
            return refresh.validar_lote(['q'], estricto=estricto)

    def test_la_carga_deja_el_codigo_roto_a_la_qa_de_la_pr(self):
        self.assertEqual(self.validar_con_codigo_roto(False), ['q'])

    def test_el_canario_avisa_del_codigo_roto(self):
        with self.assertRaises(refresh.ReglaRota):
            self.validar_con_codigo_roto(True)

    def test_una_salida_limpia_no_es_un_fallo(self):
        _, _, issue = self.correr(falla=SystemExit(0))
        issue.assert_not_called()

    def test_fuera_de_actions_no_abre_issue(self):
        _, _, issue = self.correr(falla=RuntimeError('x'), actions=False)
        issue.assert_not_called()

    @staticmethod
    def test_sin_catalogo_amazon_no_ensaya():
        with unittest.mock.patch.object(refresh, 'read_json', return_value={}), \
                unittest.mock.patch.object(refresh, 'amazon_intake') as intake:
            refresh.canario()
        intake.assert_not_called()

    def test_canario_y_publish_son_incompatibles(self):
        r = subprocess.run([sys.executable, str(ROOT / 'scripts/refresh-reading-catalogue.py'), '--canario', '--publish'],
                           capture_output=True, text=True, cwd=ROOT, check=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn('--canario nunca publica', r.stderr)

    def test_la_noche_y_el_canario_validan_con_el_mismo_codigo(self):
        import inspect
        self.assertIn('validar_lote(', inspect.getsource(refresh.assemble))
        self.assertIn('preparar_lote(', inspect.getsource(refresh.assemble))


class WorkflowCanarioTest(unittest.TestCase):
    def test_el_reloj_diurno_despacha_un_ensayo_canario(self):
        wf = yaml.safe_load((ROOT / '.github/workflows/carga-canario.yml').read_text(encoding='utf-8'))
        paso = wf['jobs']['lanzar']['steps'][0]['run']
        self.assertIn('-f dry_run=true -f canario=true', paso)
        self.assertEqual(wf['permissions'], {'actions': 'write'})

    def test_la_carga_solo_usa_canario_en_un_ensayo(self):
        texto = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        # YAML válido con el disparador manual: un «: » en el run-name lo rompía y GitHub perdía workflow_dispatch.
        wf = yaml.safe_load(texto)
        self.assertIn('canario', wf[True]['workflow_dispatch']['inputs'])
        self.assertIn('CANARIO: ${{ inputs.dry_run && inputs.canario }}', texto)
        self.assertIn('refresh-reading-catalogue.py --canario', texto)


if __name__ == '__main__':
    unittest.main()
