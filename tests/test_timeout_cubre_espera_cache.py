"""Un job que espera la caché de generados (esperar-en-pr) debe caber en su timeout con la espera entera.

09/12: Lighthouse tenía 15 min de timeout y la espera a «construir» de la puerta tiene un plazo de 15 min
(scripts/esperar_cache_main.py). En #2039 y #2040 la espera consumió 10 min y el job se canceló a mitad de
la medición: un check obligatorio en rojo sin fallo real. Margen: plazo + construir aquí si vence + el trabajo.
"""
import importlib.util
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("esperar_cache_main", ROOT / "scripts" / "esperar_cache_main.py")
ESPERA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ESPERA)

MARGEN_MIN = 20  # construir aquí si vence el plazo (~7-10 min) + el trabajo propio del job


def jobs_que_esperan():
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, job in (data.get("jobs") or {}).items():
            for step in job.get("steps") or []:
                uses = str(step.get("uses", ""))
                if "actions/materializar" in uses and str((step.get("with") or {}).get("esperar-en-pr")) == "true":
                    yield path.name, name, job.get("timeout-minutes")


class TimeoutCubreEspera(unittest.TestCase):
    def test_hay_jobs_que_esperan(self):
        self.assertTrue(list(jobs_que_esperan()))

    def test_timeout_cubre_plazo_y_margen(self):
        minimo = ESPERA.PLAZO_S // 60 + MARGEN_MIN
        for fichero, job, timeout in jobs_que_esperan():
            with self.subTest(job=f"{fichero}:{job}"):
                self.assertIsInstance(timeout, int, "timeout-minutes literal: el contrato no evalúa expresiones")
                self.assertGreaterEqual(timeout, minimo)


if __name__ == "__main__":
    unittest.main()
