import sys
import re
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ci_reflow_rotation as rot  # noqa: E402


def runs(*slots, state='done'):
    return [{'number': 100 - i, 'state': state, 'slot': s} for i, s in enumerate(slots)]


class PickSlot(unittest.TestCase):
    def test_history_of_07_11_fills_the_two_slots_run_number_left_out(self):
        # Runs de main 4113…4092 con run_number % 7: 4, 1, 6, 5, 2, 6, 4 → faltaban 0 y 3.
        history = runs(4, 1, 6, 5, 2, 6, 4)
        self.assertEqual(rot.pick_slot(history, 7), 0)
        self.assertEqual(rot.coverage(history, 7, 0)['faltan'], [0, 3])
        self.assertEqual(rot.pick_slot(runs(0) + history, 7), 3)

    def test_k_runs_in_a_row_cover_every_slot_once(self):
        history = []
        for _ in range(7):
            history.insert(0, {'number': len(history), 'state': 'done', 'slot': rot.pick_slot(history, 7)})
        self.assertEqual(sorted(r['slot'] for r in history), list(range(7)))
        self.assertEqual(rot.coverage(history, 7, 0)['faltan'], [])

    def test_when_all_are_covered_the_oldest_goes_next(self):
        self.assertEqual(rot.pick_slot(runs(3, 0, 1, 2, 4, 5, 6, 3), 7), 6)

    def test_a_running_run_reserves_its_slot(self):
        history = runs(0, state='running') + runs(1, 2, 3, 4, 5, 6)
        self.assertEqual(rot.pick_slot(history, 7), 6)  # la 0 está en curso: la más antigua de las demás
        self.assertEqual(rot.coverage(history, 7, 6)['faltan'], [0])  # en curso no cuenta como cubierta

    def test_runs_without_artifact_are_ignored(self):
        self.assertEqual(rot.pick_slot(runs(None, None, 2), 7), 0)
        self.assertEqual(rot.pick_slot([], 7), 0)


class Franjas(unittest.TestCase):
    def test_the_routes_per_run_do_not_grow_with_the_catalogue(self):
        for fichas in (0, 5000, 17333, 19146, 60000, 400000):
            k = rot.franjas(7, fichas)
            self.assertLessEqual(fichas / k, rot.MAX_FICHAS_POR_RUN)
            self.assertIn(k // 7, {2 ** n for n in range(10)})
        self.assertEqual(rot.franjas(7, 5000), 7)
        self.assertEqual(rot.franjas(7, 19146), 14)

    def test_counts_only_directories_and_refuses_a_cut_list(self):
        tree = {'truncated': False, 'tree': [{'type': 'tree'}, {'type': 'tree'}, {'type': 'blob'}]}
        with mock.patch.object(rot, 'api', return_value=tree):
            self.assertEqual(rot.contar_fichas('o/r', 't', 'sha'), 6)
        with mock.patch.object(rot, 'api', return_value={**tree, 'truncated': True}), self.assertRaises(ValueError):
            rot.contar_fichas('o/r', 't', 'sha')

    def test_the_shards_use_the_k_of_the_rotation_job_and_the_same_kinds(self):
        root = Path(__file__).resolve().parents[1]
        wf = (root / '.github/workflows/sitewide-reflow-qa.yml').read_text(encoding='utf-8')
        self.assertIn('REFLOW_DETAIL_ROTATION: ${{ needs.rotation.outputs.k }}', wf)
        self.assertIn('k: ${{ steps.pick.outputs.k }}', wf)
        js = (root / 'qa/reflow-detail-rotation.mjs').read_text(encoding='utf-8')
        kinds = js.split('recomendaciones'+chr(92)+'/(', 1)[1].split(')', 1)[0]
        self.assertEqual(tuple(kinds.split('|')), rot.TIPOS)


if __name__ == '__main__':
    unittest.main()
