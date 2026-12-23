"""Contrato de scripts/contratos_relevantes.py (ADR 0013): la puerta de la PR corre solo lo que el diff puede romper,
pero nunca menos que el núcleo, y cae a la suite completa cuando seleccionar no es seguro o no ahorra."""
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import contratos_relevantes as cr  # noqa: E402


class Seleccion(unittest.TestCase):
    def test_transversal_pide_todos(self):
        lista, motivo = cr.seleccion(['scripts/run-python-contracts.sh'], [])
        self.assertEqual(lista, cr.TODOS)
        self.assertIn('transversal', motivo)

    def test_etiqueta_en_titulo_pide_todos(self):
        lista, _ = cr.seleccion(['docs/x.md'], [], titulo='Algo [contratos-completos]')
        self.assertEqual(lista, cr.TODOS)

    def test_diff_pequeno_lleva_nucleo_y_tocados(self):
        lista, _ = cr.seleccion(['tests/test_contratos_relevantes.py'], [])
        self.assertNotEqual(lista, cr.TODOS)
        self.assertIn('tests/test_contratos_relevantes.py', lista)
        for c in cr.NUCLEO:
            if (ROOT / c).exists():
                self.assertIn(c, lista)

    def test_seleccion_grande_pide_todos(self):
        todos = cr.total_contratos()
        with mock.patch.object(cr.puerta_previa, 'elegir', return_value={c: 'x' for c in todos}):
            lista, motivo = cr.seleccion(['scripts/algo.py'], [])
        self.assertEqual(lista, cr.TODOS)
        self.assertIn('suite completa', motivo)

    def test_diff_imposible_pide_todos(self):
        salida = ROOT / '.local' / 'contratos-lista-test.txt'
        salida.parent.mkdir(exist_ok=True)
        try:
            cr.main(['--desde', 'no-existe-esta-revision-0000', '--salida', str(salida)])
            self.assertEqual(salida.read_text(encoding='utf-8').strip(), cr.TODOS)
        finally:
            salida.unlink(missing_ok=True)


class Puerta(unittest.TestCase):
    def test_los_tres_trozos_usan_la_lista_solo_en_pull_request(self):
        wf = (ROOT / '.github' / 'workflows' / 'required-merge-gate.yml').read_text(encoding='utf-8')
        pasos = re.findall(r"- name: Contratos relevantes al diff\n\s+if: github\.event_name == 'pull_request'", wf)
        self.assertEqual(len(pasos), 3)
        self.assertIn('PR_TITULO: ${{ github.event.pull_request.title }}', wf)  # por env, nunca interpolado en run

    def test_runner_filtra_antes_de_repartir(self):
        sh = (ROOT / 'scripts' / 'run-python-contracts.sh').read_text(encoding='utf-8')
        self.assertIn('ordenados "$patron" | seleccion | awk', sh)
        self.assertIn("grep -qx 'TODOS'", sh)

    def test_main_contratos_sigue_con_la_suite_entera(self):
        wf = (ROOT / '.github' / 'workflows' / 'main-contratos.yml').read_text(encoding='utf-8')
        self.assertNotIn('contratos_relevantes', wf)
        self.assertNotIn('CONTRATOS_LISTA', wf)


if __name__ == '__main__':
    unittest.main()
