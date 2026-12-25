"""Enlaces de sello -> libros: el catálogo se indexa una vez y el índice sigue al fichero."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_publisher_links as rpl  # noqa: E402


def _libro(slug, sello, estado='publicado'):
    return {'slug': slug, 'titulo': slug.title(), 'autores': ['A'], 'estado': estado, 'editorial_slug': sello}


class RenderBooksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'data').mkdir()
        self.cat = self.root / 'data' / 'reading-catalogue.json'

    def tearDown(self):
        self.tmp.cleanup()

    def escribir(self, libros, mtime):
        self.cat.write_text(json.dumps({'libros': libros}), encoding='utf-8')
        os.utime(self.cat, (mtime, mtime))

    def test_filtra_por_sello_y_estado_en_orden_del_catalogo(self):
        self.escribir([_libro('b', 's1'), _libro('x', 's2'), _libro('a', 's1'), _libro('c', 's1', 'retirado')], 1000)
        html = rpl.render_books('s1', self.root)
        self.assertLess(html.index('/libros/b/'), html.index('/libros/a/'))
        self.assertNotIn('/libros/x/', html)
        self.assertNotIn('/libros/c/', html)
        self.assertEqual(rpl.render_books('nadie', self.root), '')

    def test_lee_el_catalogo_una_vez_por_build(self):
        self.escribir([_libro('b', 's1')], 1000)
        lecturas = []
        original = rpl.catalogue_store.load
        rpl.catalogue_store.load = lambda p: lecturas.append(1) or original(p)
        try:
            for _ in range(5):
                rpl.render_books('s1', self.root)
        finally:
            rpl.catalogue_store.load = original
        self.assertEqual(len(lecturas), 1)

    def test_un_catalogo_nuevo_invalida_el_indice(self):
        self.escribir([_libro('b', 's1')], 1000)
        self.assertIn('/libros/b/', rpl.render_books('s1', self.root))
        self.escribir([_libro('b', 's1'), _libro('nuevo', 's1')], 2000)
        self.assertIn('/libros/nuevo/', rpl.render_books('s1', self.root))

    def test_titulo_sin_etiqueta_de_amazon(self):
        libro = _libro('cartas', 's1') | {'titulo': 'Cartas de Sylvia Plath, Vol IV (1956-1959): 8 (Otros mares)'}
        self.escribir([libro], 1000)
        html = rpl.render_books('s1', self.root)
        self.assertIn('>Cartas de Sylvia Plath, Vol IV (1956-1959)</a>', html)
        self.assertNotIn('Otros mares', html)

    def test_sin_catalogo_no_hay_bloque(self):
        self.assertEqual(rpl.render_books('s1', self.root), '')


if __name__ == '__main__':
    unittest.main()
