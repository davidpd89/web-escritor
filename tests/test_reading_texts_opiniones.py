"""La publicación de textos lleva también la segunda opinión que guardan los carriles (Copilot, Gemini, Meta)."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


texts = load('reading_texts_opiniones_test', 'scripts/reading-texts.py')


class Stop(Exception):
    pass


class OpinionesDeLosCarrilesTest(unittest.TestCase):
    def test_publish_merges_lane_opinions_with_the_main_ones(self):
        # 22/12: los carriles pasan --out como texto, guardan en out/clasificacion.opiniones y publish solo leía
        # CLASIFICACION: ~10 000 opiniones se quedaron en local.
        with tempfile.TemporaryDirectory() as tmp:
            out, tree = Path(tmp, 'out'), Path(tmp, 'tree')
            (tree / 'data').mkdir(parents=True)
            out.mkdir()
            data = {'libros': [{'id': i, 'estado': 'publicado'} for i in ('a', 'b', 'c')] + [{'id': 'z', 'estado': 'pendiente'}],
                    'categorias': []}
            texts.write_json(out / 'a.json', {'id': 'a', 'bloques': []})
            texts.write_json(out / 'clasificacion.opiniones', {'a': {'genero_gpt': 'Fantasía'}, 'b': {'genero_gpt': 'Terror'},
                                                              'z': {'genero_gpt': 'Poesía'}})
            principal = Path(tmp, 'clasificacion.json')
            texts.write_json(principal, {'b': {'genero_gpt': 'Romántica'}})
            texts.write_json(tree / 'data/reading-classification-gpt.json', {'c': {'genero_gpt': 'Ensayo'}})
            publisher = mock.Mock()
            publisher.publication.gh.return_value = '[]'
            publisher.clean_main_tree.return_value = tree
            with mock.patch.object(texts, 'CLASIFICACION', principal), \
                    mock.patch.object(texts.catalogue_store, 'load', return_value=data), \
                    mock.patch.object(texts.catalogue, 'index_categories'), \
                    mock.patch.object(texts, 'recuperar_interrumpida', return_value=None), \
                    mock.patch.object(texts, 'publishable_blocks', return_value=[]), \
                    mock.patch.object(texts, 'payload', return_value={}), \
                    mock.patch.object(texts, 'load_module', side_effect=Stop), \
                    mock.patch.object(texts.subprocess, 'run', side_effect=Stop):
                with self.assertRaises(Stop):
                    texts._publish_once(out, publisher)
            publicadas = texts.read_json(tree / 'data/reading-classification-gpt.json')
        self.assertEqual(publicadas, {'a': {'genero_gpt': 'Fantasía'}, 'b': {'genero_gpt': 'Romántica'},
                                      'c': {'genero_gpt': 'Ensayo'}})


if __name__ == '__main__':
    unittest.main()
