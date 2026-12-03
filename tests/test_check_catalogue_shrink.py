"""Guarda contra la desaparición masiva de libros publicados en una PR (03/12)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_catalogue_shrink', ROOT / 'scripts/check-catalogue-shrink.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def cat(n, estado='publicado', start=0):
    return {'libros': [{'id': f'lib-{i}', 'estado': estado, 'isbn13': f'978{i:010d}'} for i in range(start, start + n)]}


class Guarda(unittest.TestCase):
    def test_normal_load_passes(self):
        base = cat(1000)
        head = cat(1001)
        head['libros'][3]['estado'] = 'borrador'  # una retirada suelta de la cuarentena
        self.assertEqual(guard.verdict(base, head), [])

    def test_mass_disappearance_fails(self):
        base = cat(1000)
        head = {'libros': base['libros'][:900]}
        errors = guard.verdict(base, head)
        self.assertEqual(len(errors), 1)
        self.assertIn('100 libros publicados desaparecen', errors[0])

    def test_renamed_ids_keep_isbn_and_do_not_count(self):
        base = cat(1000)
        head = {'libros': [dict(b, id=b['id'] + '-b') for b in base['libros']]}
        self.assertEqual(guard.verdict(base, head), [])

    def test_renamed_and_drafted_counts_as_drafted(self):
        base = cat(20000)
        head = {'libros': [dict(b, id=b['id'] + '-b', estado='borrador') for b in base['libros']]}
        self.assertIn('20000 libros publicados pasan a borrador', guard.verdict(base, head)[0])

    def test_quarantine_sized_drafting_passes_but_bulk_drafting_fails(self):
        base = cat(20000)
        head = cat(20000)
        for b in head['libros'][:200]:  # 1 % = tope de la cuarentena
            b['estado'] = 'borrador'
        self.assertEqual(guard.verdict(base, head), [])
        for b in head['libros'][:1000]:
            b['estado'] = 'borrador'
        self.assertIn('pasan a borrador', guard.verdict(base, head)[0])

    def test_label_authorises(self):
        base = cat(1000)
        self.assertEqual(guard.verdict(base, {'libros': []}, labels=['retirada-masiva']), [])

    def test_drafts_in_base_are_ignored(self):
        base = cat(500, estado='borrador')
        self.assertEqual(guard.verdict(base, {'libros': []}), [])


if __name__ == '__main__':
    unittest.main()
