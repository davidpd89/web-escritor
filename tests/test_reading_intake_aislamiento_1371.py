"""Issue #1371: un volumen o una ficha defectuosa, o un aplazamiento mal leído, no tumban ni repiten la tanda."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import reading_intake_fetch as fetch  # noqa: E402
import reading_intake_pipeline as pipeline  # noqa: E402
from reading_editorial_sources import SourceError  # noqa: E402


class VolumenDefectuoso(unittest.TestCase):
    def test_volumeinfo_no_objeto_se_aisla_y_el_resto_sigue(self):
        config = {'publishers': [{'slug': 'x', 'name': 'X'}], 'google_books': {'max_results_per_page': 40}}
        bueno = {'id': 'ok'}
        fixture = {'pages': {'x': [{'items': [{'id': 'roto', 'volumeInfo': ['dato']}, bueno]}]}}
        vistos = []

        def candidato(item, allowed):
            if item['id'] == 'roto':
                raise AttributeError("'list' object has no attribute 'get'")
            vistos.append(item['id'])
            return None

        with patch.object(fetch, 'google_books_candidate', candidato):
            stats = fetch.discover(config, fixture=fixture, api_key='', max_requests=3, existing=set(),
                                   state={'items': {}}, today='2026-12-09')
        self.assertEqual(vistos, ['ok'])
        self.assertEqual(stats['errors'][0]['volume'], 'roto')
        self.assertEqual(stats['ignored'], 2)


class LectorDefectuoso(unittest.TestCase):
    def test_error_inesperado_del_lector_es_source_error_con_url(self):
        with patch.object(pipeline, '_read_edition', side_effect=AttributeError('boom')):
            with self.assertRaises(SourceError) as ctx:
                pipeline.read_edition({'provider': 'penguin'}, '', 'https://x/y')
        self.assertIn('https://x/y', str(ctx.exception))
        self.assertIn('AttributeError', str(ctx.exception))


class Aplazamientos(unittest.TestCase):
    def test_revision_fallida_de_publicado_conserva_el_aplazamiento_de_la_cache(self):
        actual = {'estado_ingesta': 'publicado', 'libro_id': 'isbn-1'}
        cache = {'estado_ingesta': 'publicado', 'retry_after': '2026-12-12', 'intentos': 1}
        self.assertTrue(pipeline.newer_pending(actual, cache))
        self.assertFalse(pipeline.newer_pending({**actual, 'retry_after': '2026-12-20'}, cache))

    def test_preventa_aplazada_vuelve_a_leerse_al_vencer_aunque_ya_no_salga_en_indices(self):
        aplazada = {'estado_ingesta': 'pendiente_datos', 'retry_after': '2026-12-01', 'fuente': 'https://p/x',
                    'motivo': 'Edición fuera de la ventana de selección configurada', 'aplazado': True,
                    'lectura': pipeline.READER_REVISION}
        definitiva = {**aplazada, 'fuente': 'https://p/y'}
        del definitiva['aplazado']
        state = {'items': {'a': aplazada, 'b': definitiva}}
        self.assertEqual(pipeline.retry_pending(state, {}, '2026-12-09'), ['https://p/x'])


if __name__ == '__main__':
    unittest.main()
