"""Guarda contra la desaparición masiva de libros publicados en una PR (03/12)."""
import importlib.util
import unittest
import unittest.mock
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
        errors, warnings = guard.evaluate(base, head)
        self.assertEqual(errors, [])
        self.assertIn('20000 libros publicados pasan a borrador', warnings[0])

    def test_drafting_never_blocks_a_load_and_bulk_drafting_warns(self):
        # David 03/12: pasar a borrador es recuperable; tumbar la carga por ello la pararía sin perder nada.
        base = cat(20000)
        head = cat(20000)
        for b in head['libros'][:200]:  # 1 % = tope de la cuarentena
            b['estado'] = 'borrador'
        self.assertEqual(guard.verdict(base, head), [])
        for b in head['libros'][:1000]:
            b['estado'] = 'borrador'
        errors, warnings = guard.evaluate(base, head)
        self.assertEqual(errors, [])
        self.assertIn('pasan a borrador', warnings[0])

    def test_gone_cap_grows_with_the_catalogue(self):
        base = cat(20000)  # 0,5 % = 100: 60 fuera pasan con este tamaño, no con 1.000 libros
        self.assertEqual(guard.verdict(base, {'libros': base['libros'][60:]}), [])
        self.assertIn('101 libros', guard.verdict(base, {'libros': base['libros'][101:]})[0])
        small = cat(1000)
        self.assertIn('60 libros', guard.verdict(small, {'libros': small['libros'][60:]})[0])

    def test_label_authorises(self):
        base = cat(1000)
        self.assertEqual(guard.verdict(base, {'libros': []}, labels=['retirada-masiva']), [])

    def test_drafts_in_base_are_ignored(self):
        base = cat(500, estado='borrador')
        self.assertEqual(guard.verdict(base, {'libros': []}), [])


class Formas(unittest.TestCase):
    """Lee el fichero único y la carpeta troceada de #1702; sin ninguno en la PR es pérdida total, no silencio."""

    def setUp(self):
        import os, subprocess, tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.run = Path(d.name), lambda *a: subprocess.run(['git', *a], cwd=d.name, check=True,
                                                                         capture_output=True)
        self.run('init', '-q')
        old = os.getcwd()
        os.chdir(d.name)
        self.addCleanup(os.chdir, old)

    def commit(self):
        self.run('add', '-A')
        self.run('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x')
        return self.run('rev-parse', 'HEAD').stdout.decode().strip()

    def trocear(self, data):
        import json
        libros = self.dir / guard.SHARDS
        libros.mkdir(parents=True)
        mitad = len(data['libros']) // 2
        (libros / '00.json').write_text(json.dumps(data['libros'][:mitad]), encoding='utf-8')
        (libros / '01.json').write_text(json.dumps(data['libros'][mitad:]), encoding='utf-8')

    def test_sharded_base_and_head_are_read(self):
        self.trocear(cat(100))
        sha = self.commit()
        self.assertEqual(len(guard.base_catalogue(sha)['libros']), 100)
        self.assertEqual(len(guard.tree_catalogue()['libros']), 100)

    def test_single_file_base_against_sharded_head(self):
        import json
        (self.dir / 'data').mkdir()
        (self.dir / guard.CATALOGUE).write_text(json.dumps(cat(100)), encoding='utf-8')
        sha = self.commit()
        (self.dir / guard.CATALOGUE).unlink()
        self.trocear(cat(100))
        self.assertEqual(guard.verdict(guard.base_catalogue(sha), guard.tree_catalogue()), [])

    def test_head_without_catalogue_is_total_loss(self):
        import os
        self.trocear(cat(100))
        sha = self.commit()
        for f in (self.dir / guard.SHARDS).iterdir():
            f.unlink()
        with unittest.mock.patch.dict(os.environ, {'BASE_SHA': sha, 'PR_LABELS': '', 'GITHUB_STEP_SUMMARY': ''}):
            self.assertEqual(guard.main(), 1)


if __name__ == '__main__':
    unittest.main()
