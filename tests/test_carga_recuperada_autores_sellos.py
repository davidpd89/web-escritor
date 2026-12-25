"""Un lote recuperado (traslado de la PR o checkpoint) también busca autores y sellos (carga del 18/12, run 50191482677).

Las rutas de recuperación publicaban con `assemble` directamente y se saltaban `autores_refresh` y `sellos_refresh`:
del 15/12 al 18/12 ningún autor nuevo pasó por Wikidata. `publicar_recuperado` es el único paso de publicación de
esas rutas; si una fase falla, se deshace solo lo suyo, se publica igual y se avisa con `degrade`.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_recuperada', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


class PublicarRecuperado(unittest.TestCase):
    def llamar(self, autores_error=None, sellos_error=None):
        orden = MagicMock()
        with patch.object(refresh, 'autores_refresh', side_effect=autores_error) as autores, \
             patch.object(refresh, 'sellos_refresh', side_effect=sellos_error) as sellos, \
             patch.object(refresh, 'assemble', return_value='ok') as assemble, \
             patch.object(refresh, 'degrade') as degrade, \
             patch.object(refresh.git_estado, 'foto', return_value='foto'), \
             patch.object(refresh.git_estado, 'restaurar') as restaurar:
            orden.attach_mock(autores, 'autores')
            orden.attach_mock(sellos, 'sellos')
            orden.attach_mock(assemble, 'assemble')
            orden.attach_mock(degrade, 'degrade')
            resultado = refresh.publicar_recuperado({'new_books': []}, checkpoint='x')
        return resultado, orden, restaurar

    def test_autores_y_sellos_antes_de_publicar(self):
        resultado, orden, restaurar = self.llamar()
        self.assertEqual(resultado, 'ok')
        nombres = [c[0] for c in orden.mock_calls]
        self.assertEqual(nombres, ['autores', 'sellos', 'assemble'])
        self.assertEqual(orden.assemble.call_args.kwargs, {'changed': True, 'amplia': True, 'checkpoint': 'x'})
        restaurar.assert_not_called()

    def test_fase_caida_se_deshace_publica_y_avisa(self):
        resultado, orden, restaurar = self.llamar(sellos_error=RuntimeError('wikidata 503'))
        self.assertEqual(resultado, 'ok')
        nombres = [c[0] for c in orden.mock_calls]
        self.assertEqual(nombres, ['autores', 'sellos', 'assemble', 'degrade'])
        self.assertEqual(orden.degrade.call_args.args[0], 'fichas de sello')
        restaurar.assert_called_once()

    def test_systemexit_de_una_fase_no_tumba_la_publicacion(self):
        resultado, orden, _ = self.llamar(autores_error=SystemExit(1))
        self.assertEqual(resultado, 'ok')
        self.assertIn('assemble', [c[0] for c in orden.mock_calls])


class RutasDeRecuperacion(unittest.TestCase):
    def test_ninguna_ruta_recuperada_publica_sin_autores_y_sellos(self):
        """Toda publicación de lote recuperado pasa por `publicar_recuperado`, no por `assemble` a secas."""
        fuente = (ROOT / 'scripts/refresh-reading-catalogue.py').read_text(encoding='utf-8')
        directas = re.findall(r"return assemble\(\{'new_books': carried", fuente)
        self.assertEqual(directas, [])
        self.assertGreaterEqual(len(re.findall(r"return publicar_recuperado\(\{'new_books': carried", fuente)), 2)


if __name__ == '__main__':
    unittest.main()
