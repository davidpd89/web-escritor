"""check-reading-data.py fuera de Actions: tantos hijos con el catálogo como quepan en la memoria libre (26/12/2026).
En local abría uno por CPU (12) y dejó el equipo con 0,2 GB libres y al lector de Amazon sin responder."""
import importlib.util
import os
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_reading_data_memoria', ROOT / 'scripts/check-reading-data.py')
puerta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(puerta)


class PuertaSegunMemoria(unittest.TestCase):
    def test_actions_y_puerta_procesos_como_siempre(self):
        with mock.patch.dict(os.environ, {'GITHUB_ACTIONS': 'true', 'PUERTA_PROCESOS': ''}):
            self.assertEqual(puerta.procesos(12, libre_mb=500), 12)
        with mock.patch.dict(os.environ, {'GITHUB_ACTIONS': '', 'PUERTA_PROCESOS': '3'}):
            self.assertEqual(puerta.procesos(12, libre_mb=500), 3)

    def test_en_local_los_que_caben_en_la_memoria_libre(self):
        with mock.patch.dict(os.environ, {'GITHUB_ACTIONS': '', 'PUERTA_PROCESOS': ''}):
            self.assertEqual(puerta.procesos(12, libre_mb=200), 1)  # 26/12: 0,2 GB libres; antes, 12
            self.assertEqual(puerta.procesos(12, libre_mb=800), 1)
            self.assertEqual(puerta.procesos(12, libre_mb=4700), 4)
            self.assertEqual(puerta.procesos(4, libre_mb=64000), 4)

    def test_los_tres_repartos_usan_procesos(self):
        texto = (ROOT / 'scripts/check-reading-data.py').read_text(encoding='utf-8')
        self.assertEqual(texto.count('ThreadPoolExecutor(workers or procesos(4))'), 2)  # scripts y artefacto
        self.assertIn('workers = workers or procesos(max(2, os.cpu_count() or 2))', texto)  # unittest


if __name__ == '__main__':
    unittest.main()
