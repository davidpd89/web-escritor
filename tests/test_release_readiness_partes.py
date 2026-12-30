"""La puerta reparte release-readiness en partes paralelas: cada check en una sola parte y ninguno perdido."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rr_partes", ROOT / "scripts/release-readiness.py")
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)


class Partes(unittest.TestCase):
    def test_particion_exacta(self):
        for partes in (1, 2, 3, 4):
            trozos = [rr.repartir(rr.CHECKS, k, partes) for k in range(1, partes + 1)]
            juntos = [c for t in trozos for c in t]
            self.assertEqual(sorted(juntos), sorted(rr.CHECKS), partes)
            self.assertEqual(len(juntos), len(set(juntos)), partes)

    def test_las_lentas_no_coinciden(self):
        trozos = [rr.repartir(rr.CHECKS, k, 3) for k in (1, 2, 3)]
        lentas = {label for label, segs in rr.PESOS.items() if segs >= 1000}
        for t in trozos:
            self.assertLessEqual(len(lentas & {label for label, _ in t}), 1)

    def test_los_pesos_nombran_checks_reales(self):
        self.assertEqual(set(rr.PESOS) - {label for label, _ in rr.CHECKS}, set())

    def test_la_puerta_corre_todas_las_partes(self):
        gate = (ROOT / ".github/workflows/required-merge-gate.yml").read_text(encoding="utf-8")
        usadas = set(re.findall(r"--parte (\d/3)", gate)) | {f"{n}/3" for n in re.findall(r"PARTE: (\d)", gate)}
        self.assertEqual(usadas & {"1/3", "2/3", "3/3"}, {"1/3", "2/3", "3/3"})


if __name__ == "__main__":
    unittest.main()
