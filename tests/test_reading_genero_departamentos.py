"""El departamento de Amazon donde los listados vieron un libro (`categorias_amazon`) le da género si no tiene."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_taxonomy as tax  # noqa: E402

KNOWN = (set(tax.FICTION_GENRES) | set(tax.NON_FICTION_GENRES) | set(tax.FALLBACK_GENRES)
         | {ident for _p, ident in tax.GENRE_RULES} | {'infantil'})


def catalogue(*genres):
    return {'categorias': [{'id': g, 'tipo': 'genero', 'activa': True} for g in genres], 'libros': []}


class DepartmentGenreTests(unittest.TestCase):
    def test_table_names_only_known_genres(self):
        self.assertEqual({g for g in tax.DEPARTMENT_GENRES.values() if g not in KNOWN}, set())

    def test_names_the_rules_miss(self):
        self.assertEqual(tax.department_genre(['Romántica > Contemporánea']), 'romance')
        self.assertEqual(tax.department_genre(['Cómics, manga y novelas gráficas > Manga']), 'comic-y-novela-grafica')
        self.assertEqual(tax.department_genre(['Policíaca, negra y suspense']), 'misterio-y-thriller')

    def test_finest_branch_first_and_umbrellas_say_nothing(self):
        self.assertEqual(tax.department_genre(['Fantasía y ciencia ficción > Ciencia ficción']), 'ciencia-ficcion')
        self.assertIsNone(tax.department_genre(['Fantasía y ciencia ficción']))
        self.assertIsNone(tax.department_genre(['Libros LGBTQ+']))
        self.assertEqual(tax.department_genre(['Arte y fotografía > Escultura']), 'arte-y-diseno')

    def test_children_and_youth_roots_give_the_age_genre(self):
        self.assertEqual(tax.department_genre(['Infantil > Fantasía']), 'infantil')
        self.assertEqual(tax.department_genre(['Juvenil > Romántica']), 'narrativa-juvenil')

    def test_most_repeated_wins_and_inactive_genres_are_skipped(self):
        paths = ['Romántica > Histórica', 'Literatura y ficción > Contemporánea', 'Erótica']
        self.assertEqual(tax.department_genre(paths), 'romance')
        self.assertEqual(tax.department_genre(paths, {'narrativa'}), 'narrativa')
        self.assertIsNone(tax.department_genre(None))
        self.assertIsNone(tax.department_genre(['', 'Sin pista']))

    def test_fallback_takes_the_department_before_the_publisher(self):
        cat = catalogue('romance', 'misterio-y-thriller')
        by_book = {}
        for i in range(3):
            cat['libros'].append({'id': f'm{i}', 'estado': 'publicado', 'autores': [f'X{i}'], 'editorial': 'Sello'})
            by_book[f'm{i}'] = {'misterio-y-thriller'}
        fallback = tax.GenreFallback(cat, by_book)
        book = {'autores': ['Nadie'], 'editorial': 'Sello', 'titulo': 'Nueva', 'categorias_amazon': ['Romántica']}
        self.assertEqual(fallback.pick(book, set()), 'romance')
        self.assertEqual(fallback.pick({**book, 'categorias_excluidas': ['romance']}, set()), 'misterio-y-thriller')
        self.assertEqual(fallback.pick({**book, 'categorias_amazon': []}, set()), 'misterio-y-thriller')


if __name__ == '__main__':
    unittest.main()
