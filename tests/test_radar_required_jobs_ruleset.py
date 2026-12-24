"""REQUIRED_JOBS de publish-radar-refresh.py nombra jobs que existen en sus workflows (deriva de #1914)."""
import importlib.util
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('prr', ROOT / 'scripts' / 'publish-radar-refresh.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
EXPRESION = re.compile(r'\$\{\{.*?\}\}')


def nombres_de_job(workflow):
    """Patrones de los `name:` de job del workflow; una expresión ${{ }} (matriz) vale por cualquier texto."""
    texto = (ROOT / '.github' / 'workflows' / workflow).read_text(encoding='utf-8')
    jobs = texto.split('\njobs:\n', 1)[1]
    # Un job sin `name:` publica su id como contexto (reflow-sitewide).
    patrones = [re.compile(re.escape(i)) for i in re.findall(r'(?m)^  ([A-Za-z0-9_-]+):\s*$', jobs)]
    for nombre in re.findall(r'(?m)^    name: *(.+?) *$', jobs):
        trozos = EXPRESION.split(nombre.strip('\'"'))
        patrones.append(re.compile('.+'.join(re.escape(t) for t in trozos)))
    return patrones


class RequiredJobsExistenTest(unittest.TestCase):
    def test_cada_contexto_es_un_job_del_workflow(self):
        for workflow, contextos in module.REQUIRED_JOBS.items():
            self.assertIn(workflow, module.WORKFLOWS, workflow)
            patrones = nombres_de_job(workflow)
            for contexto in contextos:
                self.assertTrue(any(p.fullmatch(contexto) for p in patrones), (workflow, contexto))

    def test_solo_exige_lo_que_exige_el_ruleset(self):
        """24/12: el publicador exigía nueve flujos y el ruleset dos; un enlace externo caído dejaba la noche sin libros."""
        pr = json.loads((ROOT / 'config' / 'checks-requeridos.json').read_text(encoding='utf-8'))['pr']
        self.assertEqual(set(module.WORKFLOWS), set(pr['workflows']))
        self.assertLessEqual(set(pr['requeridos']), module.required_contexts())


class ComprobarRulesetTest(unittest.TestCase):
    @staticmethod
    def ruleset(contextos):
        regla = {'type': 'required_status_checks',
                 'parameters': {'required_status_checks': [{'context': c} for c in contextos]}}
        return lambda *args: json.dumps([[regla]])

    def test_falla_si_el_ruleset_pide_un_contexto_sin_workflow(self):
        with patch.object(module, 'gh', self.ruleset([*module.required_contexts(), 'nuevo-obligatorio'])):
            with self.assertRaisesRegex(RuntimeError, 'nuevo-obligatorio'):
                module.comprobar_ruleset('o/r', module.WORKFLOWS)

    def test_pasa_si_todo_esta_cubierto(self):
        with patch.object(module, 'gh', self.ruleset(module.required_contexts())):
            module.comprobar_ruleset('o/r', module.WORKFLOWS)

    def test_ruleset_ilegible_no_tumba_la_publicacion(self):
        with patch.object(module, 'gh', lambda *a: ''):
            module.comprobar_ruleset('o/r', module.WORKFLOWS)


if __name__ == '__main__':
    unittest.main()
