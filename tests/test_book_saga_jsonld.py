"""JSON-LD de ficha: la saga del texto propio del autor entra como BookSeries + ItemList (misma obra en otra edición cuenta)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue_saga', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BookSagaTest(unittest.TestCase):
    def setUp(self):
        builder.AUTHOR_TEXTS.clear()
        builder.AUTHOR_TEXTS['ana'] = {'sagas': [{'nombre': 'Saga X', 'libros': ['El primero', 'El segundo (Bolsillo)']}]}
        self.authors = [{'nombre': 'Ana', 'slug': 'ana'}, {'nombre': 'Sin Texto', 'slug': 'otro'}]

    def tearDown(self):
        builder.AUTHOR_TEXTS.clear()

    def test_encuentra_la_saga_aunque_cambie_la_edicion(self):
        saga = builder.book_saga({'titulo': 'El segundo', 'autores': ['Ana']}, self.authors)
        self.assertEqual(saga['nombre'], 'Saga X')

    def test_sin_saga_o_sin_texto_devuelve_none(self):
        self.assertIsNone(builder.book_saga({'titulo': 'Otro libro', 'autores': ['Ana']}, self.authors))
        self.assertIsNone(builder.book_saga({'titulo': 'El primero', 'autores': ['Sin Texto']}, self.authors))
        self.assertIsNone(builder.book_saga({'titulo': 'El primero', 'autores': ['Desconocido']}, self.authors))

    def test_saga_de_amazon_si_el_autor_no_la_trae(self):
        from unittest import mock
        book = {'id': 'b1', 'titulo': 'El primero', 'autores': ['Sin Texto'], 'edicion': 'Tapa blanda', 'numero_paginas': 300,
                'saga_amazon': {'nombre': 'Saga Y', 'numero': 2, 'total': 5}}
        with mock.patch.object(builder, 'author_records', lambda: self.authors), \
                mock.patch.object(builder, 'same_author_books', lambda data, b: []), \
                mock.patch.object(builder, 'related_pool', lambda data: {'cats': {}}):
            html = builder.isbn_facts_block({'libros': [book]}, book, _pilot=True)
        self.assertIn('es el libro 2 de 5 de la saga «Saga Y»', html)

    def test_saga_amazon_es_campo_del_libro(self):
        self.assertIn('saga_amazon', builder.BOOK_FIELDS)


if __name__ == '__main__':
    unittest.main()
