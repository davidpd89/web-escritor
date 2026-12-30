"""El registro se escribe con una entrada por línea y dice lo mismo que antes."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from registro_contenido import serializar  # noqa: E402


class RegistroContenido(unittest.TestCase):
    REGISTRO = {'version': 1, 'defaults': {'status': 'public', 'jobs': ['leer']},
                'entries': [{'id': 'a', 'label': 'Ñu «uno»\nentries'}, {'id': 'b', 'jobs': []}], 'nota': 'fin'}

    def test_ida_y_vuelta_con_el_mismo_orden(self):
        texto = serializar(self.REGISTRO)
        self.assertEqual(json.loads(texto), self.REGISTRO)
        self.assertEqual(list(json.loads(texto)), list(self.REGISTRO))

    def test_una_linea_por_entrada(self):
        self.assertIn('\n{"id":"a","label":"Ñu «uno»\\nentries"},\n{"id":"b","jobs":[]}\n', serializar(self.REGISTRO))

    def test_sin_entradas_sigue_siendo_json(self):
        self.assertEqual(json.loads(serializar({'entries': []})), {'entries': []})

    def test_el_fichero_del_repositorio_ya_esta_en_ese_formato(self):
        texto = (ROOT / 'data/content-registry.json').read_text(encoding='utf-8')
        self.assertTrue(texto == serializar(json.loads(texto)), 'Reescribir con registro_contenido.serializar')

    def test_los_generadores_escriben_por_aqui(self):
        for nombre in ('build-reading-catalogue.py', 'build-atlas-pages.py', 'build-support-page.py'):
            codigo = (ROOT / 'scripts' / nombre).read_text(encoding='utf-8')
            self.assertIn('registro_contenido', codigo, nombre)
            self.assertIsNone(re.search(r'(json\.dumps\(|write_json\(\w+, )registry\b', codigo), nombre)


if __name__ == '__main__':
    unittest.main()
