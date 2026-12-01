"""1/12: tres cargas seguidas murieron con `isbn-9788410423084: la portada del almacén no coincide con su huella`.

El almacén `web-escritor-portadas-2` no abrió (clave con CRLF), la carga regeneró la portada de un libro ya publicado y
`put` la escribió en el repo sin tocar el manifiesto, que seguía dando la huella vieja. La validación paró las 900 altas
por un solo libro y el punto de guardado quedó con ese desajuste. Corrección por clase: sin almacén, `put` decide igual
que con él, y `reconcile_local` cura un punto de guardado que ya trae el desajuste."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_cover_store as store  # noqa: E402

LIBRO = 'isbn-9788410423084'  # el libro de la noche del 1/12; la regla vale para cualquier otro
BASE = 'https://davidpd89.github.io/web-escritor-portadas'


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)
        (self.root / 'data').mkdir()
        self.nombres = [f'{LIBRO}.webp', f'{LIBRO}-320.webp', 'isbn-9780000000002.webp']
        (self.root / store.MANIFEST).write_text(json.dumps(
            {'base_url': BASE, 'archivos': self.nombres, 'sha256': {n: store.digest(b'vieja:' + n.encode()) for n in self.nombres}}),
            encoding='utf-8')
        os.environ.pop(store.STORE_DIR_ENV, None)  # almacén apagado, como el 1/12

    @staticmethod
    def logico(nombre):
        return store.LOGICAL_PREFIX + nombre

    def fichero(self, nombre):
        return self.root / 'assets/reading-covers' / nombre

    def test_without_a_store_a_replaced_cover_leaves_the_manifest(self):
        self.assertIsNone(store.store_dir())
        target = store.put(self.root, self.logico(f'{LIBRO}.webp'), b'nueva')
        self.assertEqual(target.read_bytes(), b'nueva')
        self.assertIsNone(store.stored_digest(self.logico(f'{LIBRO}.webp'), self.root))
        self.assertEqual(store.stored_digest(self.logico(f'{LIBRO}-320.webp'), self.root), store.digest(b'vieja:' + f'{LIBRO}-320.webp'.encode()))

    def test_without_a_store_the_same_bytes_keep_their_entry(self):
        store.put(self.root, self.logico(f'{LIBRO}.webp'), b'vieja:' + f'{LIBRO}.webp'.encode())
        self.assertIsNotNone(store.stored_digest(self.logico(f'{LIBRO}.webp'), self.root))

    def test_a_checkpoint_with_the_mismatch_is_healed(self):
        # El punto de guardado ya trae el fichero del repo con otros bytes y el manifiesto intacto (las dos portadas).
        self.fichero(f'{LIBRO}.webp').parent.mkdir(parents=True)
        self.fichero(f'{LIBRO}.webp').write_bytes(b'nueva')
        self.fichero(f'{LIBRO}-320.webp').write_bytes(b'nueva-320')
        # Una portada del almacén sin copia en el repo no se toca, ni una cuyo fichero del repo coincide.
        sana = 'isbn-9780000000002.webp'
        self.fichero(sana).write_bytes(b'vieja:' + sana.encode())
        self.assertEqual(store.reconcile_local(self.root), sorted([f'{LIBRO}-320.webp', f'{LIBRO}.webp']))
        self.assertIsNone(store.stored_digest(self.logico(f'{LIBRO}.webp'), self.root))
        self.assertIsNone(store.stored_digest(self.logico(f'{LIBRO}-320.webp'), self.root))
        self.assertIsNotNone(store.stored_digest(self.logico(sana), self.root))
        self.assertEqual(store.reconcile_local(self.root), [])  # idempotente

    def test_nothing_to_heal_is_a_no_op(self):
        self.assertEqual(store.reconcile_local(self.root), [])
        self.assertEqual(set(store.load(self.root)['archivos']), set(self.nombres))


if __name__ == '__main__':
    unittest.main()
