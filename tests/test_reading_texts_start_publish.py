"""start_publish no deja abierto en el padre el log que hereda el hijo (DeepSource PTC-W0010, 05/12/2026).

El bucle de textos llama a start_publish en cada publicación: un descriptor sin cerrar por llamada se acumula
durante días en el proceso vivo.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reading_branch_retry import load  # noqa: E402

texts = load('texts_start_publish', 'scripts/reading-texts.py')


class StartPublishTests(unittest.TestCase):
    def test_parent_closes_log_and_child_gets_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = {}

            def popen(cmd, **kw):
                seen['stdout'] = kw['stdout']
                seen['closed_during_call'] = kw['stdout'].closed
                return mock.Mock()

            with mock.patch.object(texts, 'ROOT', Path(tmp)), mock.patch.object(texts.subprocess, 'Popen', popen):
                texts.start_publish()
            self.assertFalse(seen['closed_during_call'], 'el hijo debe recibir el log abierto')
            self.assertTrue(seen['stdout'].closed, 'el padre debe cerrar su descriptor del log')
            self.assertIn('publicación', (Path(tmp) / '.local/reading-texts/publish.log').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
