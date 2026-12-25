"""Catálogo troceado (scripts/reading_catalogue_store.py): ida y vuelta, git, coherencia y tope por fichero."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402

GITHUB_LIMIT = 100 * 1024 * 1024


def catalogo(n=50):
    return {'categorias': [{'slug': 'a'}], 'libro_categorias': [{'libro': f'lib-{i}', 'cat': 'a'} for i in range(n)],
            'libros': [{'id': f'lib-{i}', 'titulo': f'T{i}', 'estado': 'publicado'} for i in range(n)],
            'schema_version': 1}


def git(root, *args):
    return subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *args], cwd=root, check=True,
                          capture_output=True)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / store.LEGACY

    def tearDown(self):
        self.tmp.cleanup()

    def convertido(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data), encoding='utf-8')
        store.convert(self.path)

    def test_convert_preserves_order_keys_and_removes_single_file(self):
        data = catalogo()
        self.convertido(data)
        self.assertFalse(self.path.exists())
        self.assertTrue(store.is_sharded(self.path))
        self.assertEqual(store.load(self.path), data)
        self.assertEqual(list(store.load(self.path)), list(data))

    def test_book_always_lands_in_its_shard_and_unchanged_save_is_noop(self):
        catalogue = catalogo()
        self.convertido(catalogue)
        self.assertFalse(store.save(self.path, catalogue))
        catalogue['libros'][3]['titulo'] = 'Otro'
        before = {p.name: p.read_text(encoding='utf-8') for p in (self.root / store.SHARDS / 'libros').glob('*.json')}
        self.assertTrue(store.save(self.path, catalogue))
        after = {p.name: p.read_text(encoding='utf-8') for p in (self.root / store.SHARDS / 'libros').glob('*.json')}
        self.assertEqual([n for n in after if after[n] != before.get(n)], [store.shard_name('lib-3')])

    def test_removed_books_drop_empty_shards(self):
        self.convertido(catalogo())
        small = catalogo(1)
        store.save(self.path, small)
        self.assertEqual([p.name for p in (self.root / store.SHARDS / 'libros').glob('*.json')], [store.shard_name('lib-0')])
        self.assertEqual(store.load(self.path), small)

    def test_incoherent_shards_are_rejected_not_half_loaded(self):
        self.convertido(catalogo())
        victim = self.root / store.SHARDS / 'libros' / store.shard_name('lib-0')
        victim.unlink()
        with self.assertRaises(ValueError):
            store.load(self.path)

    def test_duplicate_or_missing_ids_cannot_be_saved(self):
        self.convertido(catalogo())
        dup = catalogo()
        dup['libros'].append(dict(dup['libros'][0]))
        with self.assertRaises(ValueError):
            store.save(self.path, dup)
        sin_id = catalogo()
        sin_id['libros'][0].pop('id')
        with self.assertRaises(ValueError):
            store.save(self.path, sin_id)

    def test_single_file_still_wins_until_saved(self):
        self.convertido(catalogo())
        legacy = catalogo(3)
        self.path.write_text(json.dumps(legacy), encoding='utf-8')
        self.assertEqual(store.load(self.path), legacy)
        store.save(self.path, legacy)
        self.assertFalse(self.path.exists())
        self.assertEqual(store.load(self.path), legacy)

    def test_manifest_is_written_last(self):
        # Si el proceso muere a mitad, el meta.json viejo sigue describiendo los trozos que ya había.
        self.convertido(catalogo())
        escritos = []
        real = store._write
        store._write = lambda target, text: (escritos.append(Path(target).name), real(target, text))[1]
        try:
            store.save(self.path, catalogo(3))
        finally:
            store._write = real
        self.assertEqual(escritos[-1], store.META)

    def test_forma_canonica_unica_sin_importar_el_orden_de_claves(self):
        # Clase: dos escritores con el mismo contenido y distinto orden de claves no pueden dar bytes distintos
        # (si no, cada PR de datos reordena miles de lineas). Vale para trozos, relaciones y meta.
        self.convertido(catalogo())
        a = catalogo()
        a['libros'][0] = {'titulo': 'z', 'id': 'lib-0', 'estado': 'publicado'}
        a['libro_categorias'] = [{'libro_id': 'lib-0', 'categoria_id': 'x'}]
        b = json.loads(json.dumps(a))
        b['libros'][0] = dict(reversed(list(b['libros'][0].items())))
        b['libro_categorias'] = [{'categoria_id': 'x', 'libro_id': 'lib-0'}]
        store.save(self.path, a)
        primero = store.snapshot(self.path)
        store.save(self.path, b)
        self.assertEqual(store.snapshot(self.path), primero)
        self.assertEqual(list(store.load(self.path)['libros'][0]), ['estado', 'id', 'titulo'])
        self.assertEqual(store.split(a), store.split(b))

    def test_from_git_reads_both_forms(self):
        git(self.root, 'init', '-q')
        legacy = catalogo(5)
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps(legacy), encoding='utf-8')
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-qm', 'uno')
        self.assertEqual(store.from_git(self.root, 'HEAD'), legacy)
        sharded = catalogo(30)
        self.path.write_text(json.dumps(sharded), encoding='utf-8')
        store.convert(self.path)
        git(self.root, 'add', '-A', *store.add_pathspecs(self.root))
        git(self.root, 'commit', '-qm', 'dos')
        self.assertEqual(store.from_git(self.root, 'HEAD'), sharded)
        self.assertEqual(store.from_git(self.root, 'HEAD~1'), legacy)

    def test_quitar_suelta_campos_en_las_dos_formas_y_por_las_dos_vias(self):
        git(self.root, 'init', '-q')
        data = catalogo(12)
        data['libros'][3]['resenas'] = ['larga']
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps(data), encoding='utf-8')
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-qm', 'uno')
        ligero = json.dumps(store.from_git(self.root, 'HEAD', quitar=('resenas',)))
        self.assertNotIn('resenas', ligero)
        self.assertNotIn('resenas', json.dumps(store.load(self.path, quitar=('resenas',))))
        store.convert(self.path)
        git(self.root, 'add', '-A', *store.add_pathspecs(self.root))
        git(self.root, 'commit', '-qm', 'dos')
        self.assertNotIn('resenas', json.dumps(store.from_git(self.root, 'HEAD', quitar=('resenas',))))
        self.assertNotIn('resenas', json.dumps(store.load(self.path, quitar=('resenas',))))
        self.assertIn('resenas', json.dumps(store.load(self.path)))  # sin quitar, el catálogo entero

    @unittest.skipUnless(sys.platform == 'win32', 'el candado reparte cargas entre bucles locales de Windows')
    def test_candado_una_carga_a_la_vez_y_sin_bloqueo_eterno(self):
        import time
        with store.candado():
            inicio = time.time()
            with store.candado(espera=1):  # otro tomador espera su plazo y sigue: nunca se queda colgado
                pass
            self.assertGreaterEqual(time.time() - inicio, 0.9)
        inicio = time.time()
        with store.candado(espera=1):  # libre: entra al momento
            pass
        self.assertLess(time.time() - inicio, 0.9)

    def test_tracked_files_and_largest_file(self):
        self.convertido(catalogo())
        files = store.tracked_files(self.root)
        self.assertIn(store.SHARDS + '/' + store.META, files)
        self.assertTrue(all(f.startswith(store.SHARDS + '/') for f in files))
        self.assertGreater(store.largest_file_bytes(self.path), 0)


class RealCatalogueTests(unittest.TestCase):
    def test_real_catalogue_is_sharded_coherent_and_far_from_github_limit(self):
        path = ROOT / store.LEGACY
        self.assertFalse(path.exists(), 'el catálogo único volvió: algo lo escribe sin reading_catalogue_store')
        self.assertTrue(store.is_sharded(path))
        data = store.load(path)
        self.assertTrue(data['libros'])
        # Un cuarto del límite de GitHub por fichero: años de margen al ritmo actual de altas.
        self.assertLess(store.largest_file_bytes(path), GITHUB_LIMIT // 4)


class OrdenDeEtiquetas(unittest.TestCase):
    def test_por_libro_y_sin_mover_las_de_cada_uno(self):
        """25/12/2026, #3054: añadidas al final, las etiquetas de main y las de la carga chocaban siempre."""
        rel = [{'libro_id': 'b', 'categoria_id': 'z'}, {'libro_id': 'a', 'categoria_id': 'x'}, {'libro_id': 'b', 'categoria_id': 'c'}]
        guardado = json.loads(store.split({'libros': [], 'libro_categorias': rel})[store.RELATIONS])
        self.assertEqual([(r['libro_id'], r['categoria_id']) for r in guardado], [('a', 'x'), ('b', 'z'), ('b', 'c')])


if __name__ == '__main__':
    unittest.main()
