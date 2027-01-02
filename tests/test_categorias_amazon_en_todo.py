"""Las categorías de Amazon son las mismas en los filtros, la tarjeta, la ficha, la miga y los datos estructurados.

David, 24/12: los filtros ya eran los de Amazon, pero las tarjetas, la miga y el `genre` del JSON-LD seguían con los
géneros de antes («Divulgación científica» en la tarjeta y «Ciencia y tecnología» en la ficha del mismo libro).
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_reading_catalogue_categorias', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

NAMES = {'grande': [('novela', 'Novela'), ('infantil-y-juvenil', 'Infantil y juvenil'), ('estudio-y-trabajo', 'Estudio y trabajo'),
                    ('historia-y-ensayo', 'Historia y ensayo'), ('poesia', 'Poesía')],
         'tipo': [('fantasia', 'Fantasía'), ('edad-9-12', 'De 9 a 12 años'), ('universitarios', 'Universitarios'),
                  ('ciencia-y-tecnologia', 'Ciencia y tecnología')],
         'gen': [('epica', 'Épica'), ('fisica', 'Física'), ('fantasia-y-ciencia-ficcion', 'Fantasía y ciencia ficción'),
                 ('desarrollo-y-cuestiones-personales-y-sociales', 'Desarrollo y cuestiones personales y sociales')],
         'sub': [('dragones', 'Dragones')]}


def ruta(grande, tipo='', gen='', sub=''):
    return {'grande': [grande], 'tipo': [tipo] if tipo else [], 'gen': [gen] if gen else [], 'sub': [sub] if sub else []}


VALUES = [ruta('novela', 'fantasia', 'epica', 'dragones'), ruta('estudio-y-trabajo', 'universitarios'),
          ruta('historia-y-ensayo', 'ciencia-y-tecnologia', 'fisica'), ruta('poesia'),
          ruta('infantil-y-juvenil', 'edad-9-12', 'desarrollo-y-cuestiones-personales-y-sociales'),
          ruta('infantil-y-juvenil', 'edad-9-12', 'fantasia-y-ciencia-ficcion')]
BOOKS = {'fantasia': [0], 'fisica': [1, 2], 'poesia': [3], 'infantil': [4, 5], 'solo-uni': [1]}
LINKS = {('novela', None): '/recomendaciones/categorias/novela/', ('novela', 'fantasia'): '/recomendaciones/categorias/novela/fantasia/',
          ('historia-y-ensayo', None): '/recomendaciones/categorias/historia-y-ensayo/'}


class CategoriasEnTodo(unittest.TestCase):
    def setUp(self):
        routes = {'names': NAMES, 'values': VALUES, 'routes': [], 'books': BOOKS, 'order': {}, 'heredadas': frozenset()}
        for p in (mock.patch.object(m, 'amazon_routes', lambda: routes), mock.patch.object(m, 'category_links', lambda data, books: LINKS)):
            p.start()
            self.addCleanup(p.stop)

    def nombres(self, ident):
        return [c['nombre'] for c in m.card_genres({'id': ident})]

    def test_tarjeta(self):
        self.assertEqual(self.nombres('fantasia'), ['Fantasía', 'Épica'])
        self.assertEqual(self.nombres('fisica'), ['Ciencia y tecnología', 'Física'])  # Universitarios, detrás
        self.assertEqual(self.nombres('poesia'), ['Poesía'])
        self.assertEqual(self.nombres('infantil'), ['Infantil y juvenil', 'Fantasía y ciencia ficción'])  # sin la edad ni el cajón
        self.assertEqual(self.nombres('sin-ruta'), [])

    def test_la_tarjeta_no_mezcla_generos_de_antes(self):
        cats = [{'id': 'divulgacion-cientifica', 'slug': 'divulgacion-cientifica', 'nombre': 'Divulgación científica', 'tipo': 'genero', 'activa': True, 'orden': 1}]
        html = m.card_tags({'id': 'fisica'}, cats)
        self.assertNotIn('Divulgación', html)
        self.assertIn('href="/recomendaciones/#grande=historia-y-ensayo&amp;tipo=ciencia-y-tecnologia"', html)
        self.assertIn('Divulgación científica', m.card_tags({'id': 'sin-ruta'}, cats))  # sin rutas, lo de siempre

    def test_ficha_enlaza_a_las_paginas_que_existen(self):
        html = m.amazon_tags({'id': 'fantasia'}, limit=8, links=LINKS)
        self.assertEqual(re.findall('>([^<]+)</a>', html), ['Novela', 'Fantasía', 'Épica', 'Dragones'])
        self.assertIn('href="/recomendaciones/categorias/novela/fantasia/"', html)
        self.assertIn('#grande=novela&amp;tipo=fantasia&amp;gen=epica"', html)
        self.assertIn('href="/recomendaciones/#grande=historia-y-ensayo&amp;tipo=ciencia-y-tecnologia&amp;gen=fisica"', m.amazon_tags({'id': 'fisica'}, links=LINKS))

    def test_miga_solo_con_paginas_que_existen(self):
        self.assertEqual(m.book_trail({'id': 'fantasia'}, {}, []), [('Novela', '/recomendaciones/categorias/novela/'),
                                                                 ('Fantasía', '/recomendaciones/categorias/novela/fantasia/')])
        self.assertEqual(m.book_trail({'id': 'fisica'}, {}, []), [('Historia y ensayo', '/recomendaciones/categorias/historia-y-ensayo/')])
        self.assertEqual(m.book_trail({'id': 'solo-uni'}, {}, []), [])
        self.assertEqual(m.book_trail({'id': 'sin-ruta'}, {}, []), [])

    def test_el_tramo_juvenil_no_contradice_la_edad_del_libro(self):
        """La ficha de un libro marcado desde 16 años decía «Juvenil (desde 12 años)» en la miga y en las etiquetas."""
        routes = {'names': {**NAMES, 'tipo': [('edad-juvenil', 'Juvenil (desde 12 años)')]}, 'routes': [], 'order': {},
                  'heredadas': frozenset(), 'values': [ruta('infantil-y-juvenil', 'edad-juvenil')], 'books': {'romance': [0]}}
        pagina = {('infantil-y-juvenil', 'edad-juvenil'): '/recomendaciones/categorias/infantil-y-juvenil/edad-juvenil/'}
        with mock.patch.object(m, 'amazon_routes', lambda: routes), mock.patch.object(m, 'category_links', lambda data, books: pagina):
            self.assertEqual([t for t, _ in m.book_trail({'id': 'romance'}, {}, [])], ['Juvenil'])
            self.assertEqual(re.findall('>([^<]+)</a>', m.amazon_tags({'id': 'romance'}, links=pagina)), ['Infantil y juvenil', 'Juvenil'])

    def test_genre_del_json_ld(self):
        self.assertEqual(m.schema_genres({'id': 'fisica'}), ['Ciencia y tecnología', 'Física', 'Universitarios'])
        self.assertEqual(m.schema_genres({'id': 'infantil'}), ['Infantil y juvenil', 'Fantasía y ciencia ficción',
                                                               'Desarrollo y cuestiones personales y sociales'])
        self.assertEqual(m.schema_genres({'id': 'poesia'}), ['Poesía'])

    def test_autores_y_sellos_cuentan_los_mismos_nombres(self):
        self.assertEqual([c['nombre'] for c in m.amazon_genres({'id': 'fisica'})], ['Ciencia y tecnología'])
        self.assertEqual([c['nombre'] for c in m.amazon_genres({'id': 'infantil'})], ['Infantil y juvenil'])
        self.assertEqual([c['nombre'] for c in m.amazon_genres({'id': 'solo-uni'})], ['Universitarios'])


if __name__ == '__main__':
    unittest.main()
