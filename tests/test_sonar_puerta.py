import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import sonar_puerta as sp  # noqa: E402


def run(status='completed', conclusion=None, started='2026-12-07T12:00:00Z', name=sp.CHECK):
    return {'name': name, 'status': status, 'conclusion': conclusion, 'started_at': started,
            'details_url': 'https://sonarcloud.io/x'}


class Reloj:
    def __init__(self):
        self.t = 0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class SonarPuerta(unittest.TestCase):
    def test_failure_blocks_and_success_passes(self):
        self.assertEqual(sp.veredicto([run(conclusion='failure')])[0], 'falla')
        self.assertEqual(sp.veredicto([run(conclusion='success')])[0], 'pasa')
        self.assertEqual(sp.veredicto([run(conclusion='neutral')])[0], 'pasa')

    def test_latest_run_wins_and_other_checks_are_ignored(self):
        runs = [run(conclusion='failure', started='2026-12-07T10:00:00Z'),
                run(conclusion='success', started='2026-12-07T11:00:00Z'),
                run(conclusion='failure', name='CodeRabbit')]
        self.assertEqual(sp.veredicto(runs)[0], 'pasa')

    def test_missing_or_running_waits(self):
        self.assertEqual(sp.veredicto([])[0], 'espera')
        self.assertEqual(sp.veredicto([run(status='in_progress')])[0], 'espera')

    def test_main_fails_on_failure_without_waiting(self):
        r = Reloj()
        self.assertEqual(sp.main(['abc123'], leer=lambda s: [run(conclusion='failure')], dormir=r.dormir, reloj=r), 1)
        self.assertEqual(r.t, 0)

    def test_main_waits_until_sonar_finishes(self):
        r = Reloj()
        respuestas = iter([[], [run(status='in_progress')], [run(conclusion='success')]])
        self.assertEqual(sp.main(['abc123'], leer=lambda s: next(respuestas), dormir=r.dormir, reloj=r), 0)
        self.assertEqual(r.t, 2 * sp.CADA_S)

    def test_absent_sonar_opens_after_timeout(self):
        r = Reloj()
        self.assertEqual(sp.main(['abc123'], leer=lambda s: [], dormir=r.dormir, reloj=r), 0)
        self.assertGreaterEqual(r.t, sp.ESPERA_S)

    def test_rejects_non_sha_argument(self):
        self.assertEqual(sp.main(['--x']), 2)
        self.assertEqual(sp.main([]), 2)

    def test_gate_runs_it_for_pull_requests(self):
        wf = (ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/sonar_puerta.py', wf)
        self.assertIn('checks: read', wf)


if __name__ == '__main__':
    unittest.main()
