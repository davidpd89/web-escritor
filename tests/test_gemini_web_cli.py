"""El modo web necesita CDP explícito y nunca cae en la API ni en ChatGPT."""
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import gemini_web
import llm_api

spec = importlib.util.spec_from_file_location('reading_texts_gemini_cli', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)


class GeminiWebCLI(unittest.TestCase):
    def test_missing_port_rejected_before_loading_or_sending(self):
        with patch.object(texts.catalogue_store, 'load') as load, patch('sys.stderr', io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                texts.main(['run', '--proveedor', 'gemini-web'])
        self.assertEqual(caught.exception.code, 2)
        load.assert_not_called()

    def test_web_uses_explicit_port_and_exclusive_state_without_api(self):
        args = SimpleNamespace(proveedor='gemini-web', estado=Path('gemini-state.json'),
                               hours=0, port=9229)
        send = SimpleNamespace(origen='gemini-web')
        with patch.object(texts, 'read_json', return_value={}) as read, \
             patch.object(texts.catalogue_store, 'load', return_value={}), \
             patch.object(texts.catalogue, 'index_categories'), \
             patch.object(gemini_web, 'make_send', return_value=send) as web, \
             patch.object(llm_api, 'make_send') as api:
            texts.loop(args)
        read.assert_called_once_with(args.estado, None)
        web.assert_called_once_with(9229)
        api.assert_not_called()
        self.assertIs(args.send, send)

    def test_existing_chat_default_port_is_preserved(self):
        with patch.object(texts.catalogue_store, 'load', return_value={}), \
             patch.object(texts.catalogue, 'index_categories'), patch.object(texts, 'loop') as loop:
            texts.main(['run', '--hours', '0'])
        self.assertEqual(loop.call_args.args[0].port, 9240)

    def test_direct_web_default_state_does_not_overwrite_shared_state(self):
        args = SimpleNamespace(proveedor='gemini-web', hours=0, port=9229)
        with patch.object(texts, 'read_json', return_value={}) as read, \
             patch.object(texts.catalogue_store, 'load', return_value={}), \
             patch.object(texts.catalogue, 'index_categories'), \
             patch.object(gemini_web, 'make_send', return_value=SimpleNamespace(origen='gemini-web')):
            texts.loop(args)
        path = read.call_args.args[0]
        self.assertNotEqual(path, texts.STATE)
        self.assertTrue(path.name.startswith('state-gemini-web-'))


if __name__ == '__main__':
    unittest.main()
