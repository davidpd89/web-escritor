"""El contrato previo a la PR identifica entidades fragmentadas por libro para la cuarentena."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import reading_catalogue_store as store
from contrato_libros import incumplen
from reading_intake_core import _ENTITY_WITH_PEOPLE, canonical_authors, split_authors


class InstitutionAuthorsSmoke(unittest.TestCase):
    def test_institution_boundaries_name_affected_books(self):
        failures = {}
        for book in store.load(ROOT / 'data/reading-catalogue.json')['libros']:
            authors = book.get('autores', [])
            joined = ', '.join(authors)
            if _ENTITY_WITH_PEOPLE.fullmatch(joined):
                expected = canonical_authors(split_authors([joined]))
                if authors != expected:
                    failures[book['id']] = f'{authors} -> {expected}'
        incumplen('institucion completa y personas separadas', failures)


if __name__ == '__main__':
    unittest.main()
