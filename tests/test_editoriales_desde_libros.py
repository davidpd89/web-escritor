import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import editoriales_desde_libros as mod  # noqa: E402


def ttl_page(isbn, sello, empresa):
    return (f'<link rel="canonical" href="https://www.todostuslibros.com/libros/titulo_{isbn}">'
            f'<dt>Editorial</dt><dd>{sello}</dd>'
            f'<div class="block-dato security"><strong>{empresa}<br>Calle Falsa 1, Madrid</strong></div>')


def book(isbn, editorial, **extra):
    return {'isbn13': isbn, 'editorial': editorial, **extra}


DIRECTORY = [{'nombre': 'Capitán Swing', 'slug': 'capitan-swing', 'alias': ['Capitán Swing']}]


class AsignarTest(unittest.TestCase):
    def run_asignar(self, books, pages, minimo=2, store=None):
        store = store or {'schema_version': 1, 'editoriales': []}
        calls = []

        def consulta(isbn):
            calls.append(isbn)
            value = pages.get(isbn, '')
            if isinstance(value, Exception):
                raise value
            return value
        stats = mod.asignar(books, store, DIRECTORY, {'capitan swing'}, {'capitan-swing'}, consulta, minimo,
                            '2026-12-15')
        return stats, store, calls

    def test_enlaza_ficha_existente_con_otra_escritura_sin_red(self):
        books = [book('9788412345678', 'Capitan Swing S.l')]
        stats = mod.asignar(books, {'schema_version': 1, 'editoriales': []}, DIRECTORY, set(), set(), None, 3,
                            '2026-12-15')
        self.assertEqual(books[0]['editorial_slug'], 'capitan-swing')
        self.assertEqual(books[0]['editorial'], 'Capitán Swing')
        self.assertEqual(stats['enlazados_ficha_existente'], 1)

    def test_crea_sello_confirmado_por_ttl_y_enlaza_todos(self):
        books = [book('9788411111111', 'Hoja de Lata S.L.'), book('9788411111112', 'Hoja de Lata')]
        pages = {'9788411111111': ttl_page('9788411111111', 'Hoja de Lata', 'Hoja de Lata Editorial SL')}
        stats, store, _ = self.run_asignar(books, pages)
        self.assertEqual(stats['sellos_creados'], 1)
        record = store['editoriales'][0]
        self.assertEqual(record['nombre'], 'Hoja de Lata')
        self.assertTrue(record['fuentes'][0]['url'].startswith('https://www.todostuslibros.com/libros/'))
        self.assertEqual({b['editorial_catalogo_slug'] for b in books}, {record['slug']})

    def test_grupo_es_el_sello_con_otra_escritura_o_el_grupo_limpio(self):
        self.assertEqual(mod.group_for('Uned', 'Editorial UNED'), 'Uned')
        self.assertEqual(mod.group_for('El Séptimo Cielo', 'ElSeptimoCielo'), 'El Séptimo Cielo')
        self.assertEqual(mod.group_for('Capitán Swing', 'CAPITÁN SWING LIBROS'), 'Capitán Swing')
        self.assertEqual(mod.group_for('Alianza Editorial', 'Nombre de la empresa: GRUPO ANAYA.'), 'Grupo Anaya')
        self.assertEqual(mod.group_for('Planeta', 'Grupo Planeta'), 'Grupo Planeta')
        self.assertEqual(mod.group_for('Taurus', 'Penguin Random House Grupo Editorial'),
                         'Penguin Random House Grupo Editorial')
        self.assertEqual(mod.group_for('Sello', 'if {'), 'Sello')

    def test_repara_grupos_de_fichas_antiguas(self):
        store = {'editoriales': [{'nombre': 'Capitán Swing Libros', 'grupo': 'CAPITÁN SWING LIBROS'},
                                 {'nombre': 'Fandom Books', 'grupo': 'GRUPO ANAYA'},
                                 {'nombre': 'Lumen', 'grupo': 'Penguin Random House Grupo Editorial'}]}
        self.assertEqual(mod.reparar_grupos(store), 2)
        self.assertEqual([p['grupo'] for p in store['editoriales']],
                         ['Capitán Swing Libros', 'Grupo Anaya', 'Penguin Random House Grupo Editorial'])
        self.assertEqual(mod.reparar_grupos(store), 0)

    def test_no_crea_si_ttl_da_otro_sello(self):
        books = [book('9788411111111', 'Penguin Random House Grupo Editorial'),
                 book('9788411111112', 'Penguin Random House Grupo Editorial')]
        pages = {i: ttl_page(i, 'Lumen', 'Penguin Random House Grupo Editorial') for i in ('9788411111111', '9788411111112')}
        stats, store, _ = self.run_asignar(books, pages)
        self.assertEqual(store['editoriales'], [])
        self.assertEqual(stats['sin_confirmar'], 1)
        self.assertFalse(any(mod.linked(b) for b in books))

    def test_no_consulta_isbn_extranjero_ni_bajo_minimo(self):
        books = [book('9781234567890', 'Lulu.com'), book('9781234567891', 'Lulu.com'), book('9788499999999', 'Solo Uno')]
        stats, store, calls = self.run_asignar(books, {})
        self.assertEqual(calls, [])
        self.assertEqual(store['editoriales'], [])

    def test_corte_de_la_fuente_guarda_lo_hecho(self):
        books = [book('9788411111111', 'Alfa'), book('9788411111112', 'Alfa'),
                 book('9788422222221', 'Beta'), book('9788422222222', 'Beta')]
        pages = {'9788411111111': ttl_page('9788411111111', 'Alfa', 'Alfa Ediciones SL'),
                 '9788422222221': HTTPError('u', 429, 'too many', {}, None)}
        stats, store, _ = self.run_asignar(books, pages)
        self.assertEqual(stats['sellos_creados'], 1)
        self.assertEqual(stats['fuente_cortada_429'], 1)


if __name__ == '__main__':
    unittest.main()
