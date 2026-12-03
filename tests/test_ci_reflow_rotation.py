import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ci_reflow_rotation as rot  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class PickCursor(unittest.TestCase):
    def test_continues_where_the_last_green_main_run_left_it(self):
        history = [{'number': 9, 'state': 'done', 'cursor': 1234}, {'number': 8, 'state': 'done', 'cursor': 99}]
        self.assertEqual(rot.pick_cursor(history), 1234)

    def test_runs_without_cursor_are_skipped(self):
        # Un run de main que el selector dejó sin reflow (no hay cursor) no rompe la cadena.
        history = [{'number': 9, 'state': 'done', 'cursor': None}, {'number': 8, 'state': 'done', 'cursor': 77}]
        self.assertEqual(rot.pick_cursor(history), 77)

    def test_no_history_gives_none(self):
        self.assertIsNone(rot.pick_cursor([]))
        self.assertIsNone(rot.pick_cursor([{'number': 1, 'state': 'done', 'cursor': None}]))

    def test_spread_stays_in_the_hash_space_and_separates_consecutive_runs(self):
        a, b = rot.spread(1000), rot.spread(1001)
        self.assertTrue(0 <= a < rot.SPACE and 0 <= b < rot.SPACE)
        self.assertGreater(abs(a - b), rot.SPACE // 100)


class Workflow(unittest.TestCase):
    def test_the_workflow_wires_budget_cursor_and_artifact(self):
        wf = (ROOT / '.github' / 'workflows' / 'sitewide-reflow-qa.yml').read_text(encoding='utf-8')
        # Presupuesto del plan por job (main 1000, PR menos); si el plan no da salida, el completo.
        self.assertIn("REFLOW_DETAIL_BUDGET: ${{ needs.plan.outputs.detail_budget || '1000' }}", wf)
        self.assertIn('REFLOW_CURSOR: ${{ needs.rotation.outputs.cursor }}', wf)
        self.assertIn('name: reflow-cursor-${{ steps.reflow.outputs.next_cursor }}', wf)
        self.assertRegex(rot.ARTIFACT.pattern, r'reflow-cursor')
        # La fracción fija 1/K hacía crecer la duración con el catálogo: no debe volver.
        self.assertNotIn('REFLOW_DETAIL_ROTATION', wf)


if __name__ == '__main__':
    unittest.main()
