"""H1 de ficha: único en el catálogo. Los homónimos añaden lo que los distingue (autor, editorial, formato, ISBN)."""
import collections
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_catalogue_h1', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BookHeadingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        cls.books = builder.published_books(cls.data)

    def test_ningun_h1_se_repite(self):
        headings = builder.book_headings(self.data)  # una vez: sin caché activa, cada llamada recorre el catálogo
        counts = collections.Counter(' · '.join(headings.get(b['id']) or (builder.display_title(b['titulo']),)) for b in self.books)
        self.assertEqual([h for h, n in counts.items() if n > 1], [])

    def test_sin_homonimo_el_h1_es_el_titulo_limpio(self):
        titles = collections.Counter(builder.display_title(b['titulo']).casefold() for b in self.books)
        solo = next(b for b in self.books if titles[builder.display_title(b['titulo']).casefold()] == 1)
        self.assertNotIn(solo['id'], builder.book_headings(self.data))
        self.assertEqual(builder.book_heading(self.data, solo), builder.display_title(solo['titulo']))

    def test_solo_lleva_isbn_quien_no_se_distingue_de_otra_forma(self):
        def libro(n, editorial):
            return {'id': n, 'isbn13': '978000000000' + n, 'titulo': 'El principito', 'autores': ['Antoine'], 'editorial': editorial}
        antes, builder.published_books = builder.published_books, lambda data: data['libros']
        try:
            h = builder.book_headings({'libros': [libro('1', 'Alma'), libro('2', 'Alma'), libro('3', 'Salamandra')]})
        finally:
            builder.published_books = antes
        self.assertEqual([h[n][1] for n in '123'], ['9780000000001', '9780000000002', 'Salamandra'])


class EditionSubtitleTest(unittest.TestCase):
    def test_sin_corchetes_sueltos_ni_numero_de_tomo_ni_repetidos(self):
        a, b, c = ({'titulo': t} for t in (
            'La cámara secreta (Harry Potter [edición con la portada ilustrada por Jonny Duddle] 2)',
            'La cámara secreta (Harry Potter 2)',
            'La cámara secreta (edición con marcapáginas) (Edición con marcapáginas)'))
        self.assertEqual(builder.edition_subtitle(a, [a, b]), 'Edición con la portada ilustrada por Jonny Duddle')
        self.assertEqual(builder.edition_subtitle(b, [a, b]), '')
        self.assertEqual(builder.edition_subtitle(c, [c, b]).casefold(), 'edición con marcapáginas')


if __name__ == '__main__':
    unittest.main()
