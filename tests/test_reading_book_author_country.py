"""P10-16 paso 2: el país del autor (P27 de Wikidata, guardado en la ficha del autor por el paso 1) llega a la ficha
del libro como fila de la ficha técnica y como nacionalidad de la Person del JSON-LD. Sin país, nada."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogue_builder_country', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

AUTHORS = [
    {'nombre': 'Ana Uno', 'slug': 'ana-uno', 'pais': 'España', 'pais_wikidata': 'Q29'},
    {'nombre': 'Berta Dos', 'slug': 'berta-dos', 'pais': 'Argentina', 'pais_wikidata': 'Q414'},
    {'nombre': 'Carla Tres', 'slug': 'carla-tres', 'pais': 'España', 'pais_wikidata': 'Q29'},
    {'nombre': 'Sin País', 'slug': 'sin-pais'},
]


class AuthorCountryTest(unittest.TestCase):
    def test_countries_follow_authorship_without_repeats(self):
        book = {'autores': ['Ana Uno', 'Berta Dos', 'Carla Tres', 'Sin País', 'Desconocida']}
        self.assertEqual(builder.author_countries(book, AUTHORS), ['España', 'Argentina'])

    def test_no_country_means_no_row(self):
        self.assertEqual(builder.author_countries({'autores': ['Sin País', 'Desconocida']}, AUTHORS), [])

    def test_book_page_shows_the_row_and_the_nationality(self):
        source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        render = source[source.index('def render_book('):source.index('AUDIENCES=')]
        rows = source[source.index('def technical_rows('):source.index('def data_strip(')]
        self.assertIn("'País del autor'", rows)
        self.assertIn("author_countries(b)", rows)
        self.assertIn("'nationality':{'@type':'Country','name':pais_de_autor(a)}", render)

    def test_manda_la_nacionalidad_de_la_descripcion(self):
        casos = [
            ('Estados Unidos', 'escritora chilena', 'Chile'),
            ('España', 'periodista y escritor cubano', 'Cuba'),
            ('República de Florencia', 'poeta italiano', 'Italia'),
            ('España en el Festival de la Canción de Eurovisión 2010', 'cantante y locutor de radio español', 'España'),
            (None, 'novelista argentina', 'Argentina'),
        ]
        for pais, descripcion, esperado in casos:
            with self.subTest(descripcion=descripcion):
                self.assertEqual(builder.pais_de_autor({'pais': pais, 'wikidata_descripcion': descripcion}), esperado)

    def test_un_gentilicio_que_no_es_la_nacionalidad_no_cambia_el_pais(self):
        for descripcion in ('escritor en lengua alemana', 'escritor de origen irlandés', 'escritor hispano-argentino',
                            'historiador británico y estadounidense', 'profesora de literatura francesa',
                            'traductor al español', 'escritor', '', None):
            with self.subTest(descripcion=descripcion):
                self.assertEqual(builder.pais_de_autor({'pais': 'Suiza', 'wikidata_descripcion': descripcion}), 'Suiza')


if __name__ == '__main__':
    unittest.main()
