"""Contrato de autores: todo campo que escribe un enriquecedor está admitido (la carga del 05/12 cayó por wikidata_descripcion)."""
import importlib.util
import re
import sys
import tempfile
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("builder_author_fields", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

BASE = {'slug': 'ana-lopez', 'nombre': 'Ana López', 'nacimiento': '1970',
        'descripcion': 'Autora de novela contemporánea con varios títulos publicados en español.',
        'fuentes': [{'titulo': 'Ficha', 'url': 'https://example.com/ana'}], 'fecha_verificacion': '2026-12-01'}


class AuthorContractFieldsTest(unittest.TestCase):
    def load(self, autor):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'a.json'
            f.write_text(json.dumps({'schema_version': 1, 'autores': [autor]}), encoding='utf-8')
            return builder.load_author_records(f)

    def test_enricher_fields_are_admitted(self):
        # Clase de fallo: cualquier author['campo'] = ... del enriquecedor debe estar en el contrato.
        src = (ROOT / 'scripts/enrich-reading-authors.py').read_text(encoding='utf-8')
        escritos = set(re.findall(r"author\[['\"]([a-z_]+)['\"]\]\s*=(?!=)", src)) | set(re.findall(r"author\.setdefault\(['\"]([a-z_]+)['\"]", src))
        obligatorios = {'slug', 'nombre', 'descripcion', 'fuentes', 'fecha_verificacion'}
        self.assertTrue({'wikidata_descripcion', 'wikidata'} <= escritos)
        self.assertEqual(escritos - builder.AUTHOR_OPTIONAL_FIELDS - obligatorios, set())

    def test_author_with_wikidata_description_loads(self):
        self.load({**BASE, 'wikidata': 'Q123', 'wikidata_descripcion': 'novelista chilena'})

    def test_empty_wikidata_description_is_rejected(self):
        with self.assertRaises(Exception):
            self.load({**BASE, 'wikidata_descripcion': '  '})


if __name__ == '__main__':
    unittest.main()
