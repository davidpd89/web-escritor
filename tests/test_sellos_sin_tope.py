"""Fichas de sello sin cupo propio en la carga (18/12/2026).

Medido: la carga probaba 30 claves de sello por noche y dejó 859 en cola (26 altas la noche del 18/12). El plazo del
job ya reserva el tiempo de publicar y un 403/429 de la fuente corta la ronda guardando lo hecho; el cupo fijo solo
frenaba la cola. Contrato: con plazo de job no hay tope; sin plazo (ensayo local) se prueban unas pocas.
"""
import importlib.util
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_sellos_sin_tope', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


class SellosSinTope(unittest.TestCase):
    def tope_con(self, limite):
        seen = {}

        def procesar(root, **kwargs):
            seen.update(kwargs)
            return {}, False

        with patch('editoriales_desde_libros.procesar', procesar), \
                patch('reading_ttl_source.consulta_ttl', lambda: None), \
                patch.object(refresh.publisher.publication, 'limite_del_job', lambda: limite), \
                patch.object(refresh, 'write_if_changed', lambda *a, **k: None):
            refresh.sellos_refresh()
        return seen['max_sellos']

    def test_con_plazo_de_job_no_hay_cupo(self):
        self.assertIsNone(self.tope_con(time.monotonic() + 3600))

    def test_sin_plazo_prueba_unas_pocas(self):
        self.assertEqual(self.tope_con(None), refresh.SELLOS_SIN_PLAZO)


if __name__ == '__main__':
    unittest.main()
