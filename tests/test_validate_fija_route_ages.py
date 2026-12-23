"""validate() fija ROUTE_AGES como fija OFFERS_SWEEP (#2728, fila 2026-12-23 de .ci/pendientes/actions).

#2728 se puso roja en Contratos 1/3 y en el humo porque render_hub, llamado fuera de render_outputs, pintaba
Infantil y juvenil sin el tramo de edad: set_route_ages solo lo llamaba render_outputs. Ahora lo fija validate,
por donde pasa toda forma de pintar, y ningún llamador tiene que acordarse. La prueba de comportamiento es
tests/test-reading-catalogue.py: compara render_hub con recomendaciones/index.html sin llamar a set_route_ages.
"""
import importlib.util
import inspect
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_reading_catalogue_route_ages', ROOT / 'scripts' / 'build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class ValidateFijaRouteAges(unittest.TestCase):
    def test_validate_llama_a_set_route_ages(self):
        self.assertIn('set_route_ages(books)', inspect.getsource(builder.validate))

    def test_render_outputs_no_depende_de_una_llamada_aparte(self):
        self.assertNotIn('set_route_ages(', inspect.getsource(builder.render_outputs))


if __name__ == '__main__':
    unittest.main()
