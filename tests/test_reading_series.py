"""Sagas en orden (D3): la serie sale del título y solo cuenta con dos entregas distintas del mismo autor."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_series as rs  # noqa: E402


def book(i, titulo, autores=('A',), formato='tapa-blanda'):
    return {'id': i, 'titulo': titulo, 'autores': list(autores), 'formato_edicion': formato}


class EntryTest(unittest.TestCase):
    def test_reads_series_and_number(self):
        self.assertEqual(rs.entry('Casa de cielo y aliento (Ciudad Medialuna 2)'), ('Ciudad Medialuna', 2))
        self.assertEqual(rs.entry('Twisted Love (Serie Twisted, 1) (Novela)'), ('Serie Twisted', 1))
        self.assertEqual(rs.entry('Heartless Hunter (Crimson Moth. Libro 1): Ella salva brujas'), ('Crimson Moth', 1))
        self.assertEqual(rs.entry('La piedra (Harry Potter [edición con la portada de Jonny Duddle] 1)'), ('Harry Potter', 1))

    def test_ignores_years_ages_and_bare_words(self):
        for t in ('Centenario (1926-2026)', 'Benny y Omar (Cuatrovientos +12)', 'Manual (edición 2)', 'Sin serie', 'Libro (Grade 5)'):
            self.assertIsNone(rs.entry(t), t)


class IndexTest(unittest.TestCase):
    def test_needs_two_distinct_numbers_of_same_author(self):
        books = [book(1, 'Uno (Saga X 1)'), book(2, 'Uno (Saga X 1) (edición limitada)'), book(3, 'Otro (Saga X 2)', ('B',))]
        self.assertEqual(rs.build_index(books), {})

    def test_names_normalise_across_prefixes(self):
        books = [book(1, 'Africanus (Trilogía Africanus 1)'), book(2, 'Las legiones (Africanus 2)')]
        idx = rs.build_index(books)
        self.assertEqual(set(idx), {1, 2})
        self.assertIs(idx[1], idx[2])

    def test_one_edition_per_number_prefers_same_format_then_shorter_title(self):
        books = [book(1, 'A (S 1)'), book(2, 'B (S 2) (edición limitada · Black Friday)'), book(3, 'B (S 2)', formato='tapa-dura'),
                 book(4, 'B (S 2) (Ficción)'), book(5, 'C (S 3)')]
        serie = rs.build_index(books)[1]
        self.assertEqual([(n, b['id']) for n, b in rs.ordered(serie, books[0])], [(1, 1), (2, 4), (3, 5)])
        # Mirando otra edición de la entrega 2, esa entrega es el propio libro.
        self.assertEqual([(n, b['id']) for n, b in rs.ordered(serie, books[1])], [(1, 1), (2, 2), (3, 5)])


class WorkTest(unittest.TestCase):
    def test_title_before_series_without_edition_groups(self):
        self.assertEqual(rs.work('Marfil (edición limitada · Black Friday) (Edición película) (Enfrentados 1) (Montena)'), 'Marfil')
        self.assertEqual(rs.work('Casa de cielo y aliento (Ciudad Medialuna 2)'), 'Casa de cielo y aliento')
        self.assertEqual(rs.work('Sin serie (Ficción)'), 'Sin serie (Ficción)')


class DoubtfulTest(unittest.TestCase):
    """Revisión GPT 09/12: lo dudoso se aparta entero, no se publica a medias."""

    def test_publisher_collection_is_not_a_saga(self):
        books = [book(1, 'Comedias bárbaras (Obras completas Valle-Inclán 2)'), book(2, 'Luces de bohemia (Obras completas Valle-Inclán 4)')]
        self.assertEqual(rs.build_index(books), {})

    def test_imprint_after_the_series_does_not_count(self):
        books = [book(1, 'Todo lo que nunca fuimos (Deja que ocurra, 1) (Biblioteca Alice Kellen)'),
                 book(2, 'Todo lo que somos juntos (Deja que ocurra, 2) (Biblioteca Alice Kellen)')]
        self.assertEqual(set(rs.build_index(books)), {1, 2})

    def test_two_works_with_the_same_number_set_the_series_aside(self):
        books = [book(1, 'Uno (S 1)'), book(2, 'Otro distinto (S 1)'), book(3, 'Dos (S 2)')]
        self.assertEqual(rs.build_index(books), {})

    def test_editions_of_the_same_work_are_not_a_conflict(self):
        books = [book(1, 'Las siete hermanas (edición limitada) (Las Siete Hermanas 1): La historia de Maia'),
                 book(2, 'Las siete hermanas (Las Siete Hermanas 1) (edición especial con cantos pintados)'),
                 book(3, 'La hermana sombra (Las Siete Hermanas 3)')]
        self.assertEqual(set(rs.build_index(books)), {1, 2, 3})


if __name__ == '__main__':
    unittest.main()
