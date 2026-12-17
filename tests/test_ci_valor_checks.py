"""scripts/ci_valor_checks.py y el SLO del pulso (ADR 0009): clasificación de rojos y aviso a los dos días seguidos."""
from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import ci_valor_checks as v  # noqa: E402
import pulso  # noqa: E402


def run(i, wf, sha, rama, conclusion, hora):
    return {'id': i, 'workflow': wf, 'head_sha': sha, 'head_branch': rama, 'conclusion': conclusion,
            'created_at': f'2026-12-10T{hora}:00Z', 'prs': [], 'run_attempt': 1}


class Clasificacion(unittest.TestCase):
    def test_real_flake_cancelado_y_sin_jobs(self) -> None:
        runs = [
            run(1, 'a', 's1', 'r1', 'failure', '10'), run(2, 'a', 's2', 'r1', 'success', '11'),  # real: cambió y pasó
            run(3, 'a', 's3', 'r2', 'failure', '10'), run(4, 'a', 's3', 'r2', 'success', '11'),  # flake: mismo commit
            run(5, 'a', 's4', 'r3', 'cancelled', '10'),
            run(6, 'a', 's5', 'r4', 'failure', '10'),  # sin jobs: el workflow no creó ninguno
            run(7, 'a', 's6', 'r5', 'failure', '10'),  # sin verde posterior
        ]
        v.clasificar(runs, 'x/y', Path('.'), {6: [], 1: [{}], 3: [{}], 7: [{}]})
        self.assertEqual([x.get('clase') for x in runs],
                         ['real', None, 'flake', None, 'cancelado', 'sin_jobs', 'sin_resolver'])

    def test_la_rama_separa_las_prs(self) -> None:
        # Un verde posterior de OTRA PR no convierte el rojo en «real» (error del primer análisis, 16/12).
        runs = [run(1, 'a', 's1', 'r1', 'failure', '10'), run(2, 'a', 's9', 'r2', 'success', '11')]
        v.clasificar(runs, 'x/y', Path('.'), {1: [{}]})
        self.assertEqual(runs[0]['clase'], 'sin_resolver')


class SloEnElPulso(unittest.TestCase):
    CFG = {'p50_min': 30, 'p90_min': 60, 'dias': 30}

    def t(self, dia):
        return dt.datetime(2026, 12, dia, 12, tzinfo=dt.timezone.utc)

    def medir(self, p50, p90):
        return lambda: {'p50_min': p50, 'p90_min': p90, 'prs_pequenas': 9}

    def test_un_dia_malo_no_avisa_dos_seguidos_si(self) -> None:
        bien, _, h = pulso.chequear_slo_ci(self.CFG, self.t(16), {}, self.medir(74, 633))
        self.assertTrue(bien)
        bien, texto, h = pulso.chequear_slo_ci(self.CFG, self.t(17), h, self.medir(74, 633))
        self.assertFalse(bien)
        self.assertIn('dos días seguidos', texto)

    def test_un_dia_bueno_rompe_la_racha(self) -> None:
        _, _, h = pulso.chequear_slo_ci(self.CFG, self.t(16), {}, self.medir(74, 633))
        bien, _, _ = pulso.chequear_slo_ci(self.CFG, self.t(17), h, self.medir(20, 50))
        self.assertTrue(bien)

    def test_postmerge_sin_valor_avisa_para_revisar(self) -> None:
        cfg = {**self.CFG, 'postmerge': ['x.yml'], 'sin_valor_dias': 30}
        bien, texto, _ = pulso.chequear_slo_ci(cfg, self.t(16), {}, self.medir(10, 20), lambda: ['x.yml'])
        self.assertFalse(bien)
        self.assertIn('x.yml', texto)

    def test_sin_medida_no_es_un_incumplimiento(self) -> None:
        def cae():
            raise RuntimeError('gh caído')
        self.assertIsNone(pulso.chequear_slo_ci(self.CFG, self.t(16), {}, cae)[0])


if __name__ == '__main__':
    unittest.main()
