import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('sesion_encargo', Path(__file__).resolve().parents[1]/'scripts/sesion_encargo.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class SesionEncargoTests(unittest.TestCase):
    def test_child_gets_encargo_and_exit_code_is_preserved_without_logging_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'registro.jsonl'
            code = 'import os,sys; assert os.environ["ENCARGO_ID"] == "encargo20"; sys.exit(7)'
            self.assertEqual(m.ejecutar('encargo20', 'sesion-prueba', [sys.executable, '-c', code], destino=path), 7)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([r['evento'] for r in rows], ['inicio', 'fin'])
            self.assertEqual(rows[-1]['salida'], 7)
            self.assertNotIn(code, path.read_text())
            self.assertEqual(set(rows[-1]), {'encargo','sesion','evento','fecha_utc','salida'})

    def test_identifiers_cannot_inject_paths_or_multiline_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'registro.jsonl'
            for encargo, sesion in [('../fuera', 'sesion'), ('encargo', 'sesion\nsecreto'), ('', 'sesion')]:
                with self.assertRaises(ValueError):
                    m.registrar(encargo, sesion, destino=path)
            self.assertFalse(path.exists())

    def test_record_only_does_not_launch_a_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'registro.jsonl'
            self.assertEqual(m.ejecutar('encargo20', 'sesion-prueba', [], destino=path), 0)
            self.assertEqual(len(path.read_text().splitlines()), 1)


if __name__ == '__main__':
    unittest.main()
