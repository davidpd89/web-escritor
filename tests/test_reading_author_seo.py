"""Title y description de las fichas de autor: datos propios de cada persona y nada falso («y otros libros» con uno)."""
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('build_reading_catalogue_seo', ROOT / 'scripts' / 'build-reading-catalogue.py')
b = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = b
_spec.loader.exec_module(b)


def book(titulo, editorial='Salamandra', fecha='2024-03-01'):
    return {'titulo': titulo, 'editorial': editorial, 'fecha_publicacion': fecha}


class AuthorRoleTest(unittest.TestCase):
    def test_role_from_biography(self):
        self.assertEqual(b.author_role('Neil Gaiman es un escritor y guionista británico nacido en Portchester en 1960.'), 'escritor y guionista británico')
        self.assertEqual(b.author_role('Roberto Saviano (Nápoles, 1979) es un escritor, periodista y guionista italiano. Con veintiséis…'), 'escritor, periodista y guionista italiano')

    def test_no_role_without_profession(self):
        self.assertEqual(b.author_role('La hija del veneno es la séptima novela de Sheila Masterson.'), '')
        self.assertEqual(b.author_role('Arturo Pérez-Reverte nació en Cartagena en 1951.'), '')


class AuthorSeoTest(unittest.TestCase):
    def test_single_book_does_not_claim_more(self):
        a = {'nombre': 'Ana Prueba', 'tipo': 'bibliografico', 'descripcion': ''}
        title, meta = b.author_seo(a, [book('El faro')], None, [], False, True)
        self.assertEqual(title, 'Libros de Ana Prueba: «El faro»')
        self.assertNotIn('otros libros', title)
        self.assertIn('«El faro», de Ana Prueba', meta)
        self.assertIn('Salamandra, 2024', meta)

    def test_several_books_list_titles_and_role(self):
        a = {'nombre': 'Ana Prueba', 'tipo': 'bibliografico', 'biografia_breve': 'Ana Prueba es una novelista gallega que vive en Vigo.'}
        books = [book('Uno'), book('Dos'), book('Tres'), book('Cuatro')]
        title, meta = b.author_seo(a, books, None, [{'nombre': 'Novela negra'}], True, True)
        self.assertEqual(title, 'Libros de Ana Prueba: Uno, Dos y más')
        self.assertTrue(meta.startswith('Libros de Ana Prueba, novelista gallega: Uno, Dos, Tres y más.'), meta)
        self.assertLessEqual(len(meta), 158)

    def test_own_text_uses_where_to_start_and_sagas(self):
        a = {'nombre': 'Ana Prueba', 'tipo': 'bibliografico'}
        own = {'intro': 'Ana Prueba es una escritora.', 'por_donde_empezar': [{'titulo': 'Uno'}, {'titulo': 'Dos'}],
               'sagas': [{'nombre': 'La Saga'}]}
        title, meta = b.author_seo(a, [book('Uno')], own, [], True, True)
        self.assertIn('por dónde empezar: Uno o Dos', meta)
        self.assertIn('La Saga', meta)
        self.assertLessEqual(len(title), 60)

    def test_sagas_en_el_titulo(self):
        a = {'nombre': 'Ana Huang', 'tipo': 'bibliografico'}
        libros = [book(t) for t in ('Twisted 1', 'Twisted 2', 'Twisted 3', 'Rey de la ira')]
        title, meta = b.author_seo(a, libros, None, [], True, True, [('Twisted', 4), ('Reyes del pecado', 3)])
        self.assertEqual(title, 'Libros de Ana Huang en orden: Twisted y Reyes del pecado')
        self.assertTrue(meta.startswith('Libros de Ana Huang en orden: Twisted (4 libros) y Reyes del pecado (3 libros).'), meta)
        self.assertLessEqual(len(meta), 158)
        # 27/12: no cabía con «Libros de» y el título de Sarah J. Maas, Sanderson o Läckberg se quedaba sin su saga.
        maas = b.author_seo({**a, 'nombre': 'Sarah J. Maas'}, libros, None, [], True, True, [('Una corte de rosas y espinas', 5)])[0]
        self.assertEqual(maas, 'Sarah J. Maas en orden: Una corte de rosas y espinas')
        larga = b.author_seo(a, libros, None, [], True, True, [('Una saga con un nombre larguísimo que no cabe en Google', 4)])[0]
        self.assertEqual(larga, 'Libros de Ana Huang: Twisted 1, Twisted 2 y más')

    def test_coleccion_de_editorial_no_es_saga_del_autor(self):
        libro = {**book('Uno'), 'id': 'uno'}
        for autores, esperado in ((['Ana Prueba'], [('Mareas', 3)]), (['Ana Prueba', 'B', 'C', 'D'], []), (['Otra'], [])):
            datos = {'nombre': 'Mareas', 'slug': 'mareas', 'autores': autores, 'entregas': [1, 2, 3]}
            with mock.patch.object(b, 'saga_page_of', lambda data, x, s=datos: s):
                self.assertEqual(b.author_saga_names({}, {'nombre': 'Ana Prueba'}, [libro]), esperado)

    def test_un_genero_sale_una_vez_aunque_venga_de_amazon_y_del_catalogo(self):
        nuestro = {'id': 'infantil', 'nombre': 'Infantil y juvenil', 'tipo': 'genero'}
        de_amazon = {'id': 'infantil-y-juvenil', 'nombre': 'Infantil y juvenil', 'tipo': 'genero'}
        with mock.patch.object(b, 'amazon_genres', lambda x: x['amazon']), mock.patch.object(b, 'categories', lambda data, x: [nuestro]), \
                mock.patch.object(b, 'public', lambda cats: cats):
            self.assertEqual(b.author_genres({}, [{'amazon': [de_amazon]}, {'amazon': []}]), [de_amazon])

    def test_la_saga_mas_leida_va_primero_aunque_tenga_menos_libros(self):
        """Eloy Moreno, 02/01: el título de Google llevaba una colección de cuentos y no «Invisible»."""
        sagas = {'larga': {'nombre': 'Cuentos', 'slug': 'cuentos', 'autores': ['Ana Prueba'], 'entregas': [1, 2, 3, 4]},
                 'leida': {'nombre': 'Mareas', 'slug': 'mareas', 'autores': ['Ana Prueba'], 'entregas': [1, 2]}}
        libros = [{**book(i), 'id': i} for i in sagas]
        with mock.patch.object(b, 'saga_page_of', lambda data, x: sagas[x['id']]), \
                mock.patch.object(b, 'audit_ratings', lambda: {'larga': (4.8, 90), 'leida': (4.5, 9000)}):
            self.assertEqual(b.author_saga_names({}, {'nombre': 'Ana Prueba'}, libros), [('Mareas', 2), ('Cuentos', 4)])


if __name__ == '__main__':
    unittest.main()
