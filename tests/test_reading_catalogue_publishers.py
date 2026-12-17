"""Sellos del catálogo fuera del directorio de manuscritos; sin red."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_catalogue_publishers import PublisherError, catalogue_publisher, clean_group, display_name, slugify, NOMBRE_MAX, SLUG_MAX

SOURCE = 'https://www.penguinlibros.com/es/libros/1-libro-x-9780140328721'
DIRECTORY = {'alfaguara', 'grijalbo'}


def make(name, store=None, **kw):
    store = store if store is not None else {'schema_version': 1, 'editoriales': []}
    return catalogue_publisher(name, store, kw.get('source', SOURCE), '2026-10-22',
                               directory_names=kw.get('names', DIRECTORY), directory_slugs=kw.get('slugs', {'alfaguara'}),
                               group=kw.get('group', '')), store


class CataloguePublisherTests(unittest.TestCase):
    def test_display_names_keep_acronyms_and_small_words(self):
        self.assertEqual(display_name('PENGUIN CLÁSICOS'), 'Penguin Clásicos')
        self.assertEqual(display_name('DK'), 'DK')
        self.assertEqual(display_name('B DE BLOK'), 'B de Blok')
        self.assertEqual(slugify('Penguin Clásicos'), 'penguin-clasicos')

    def test_new_sello_is_registered_once_with_its_source(self):
        first, store = make('DEBATE')
        again, _ = make('Debate', store, source=SOURCE.replace('/1-libro', '/2-libro'))
        self.assertEqual((first['slug'], first['nombre']), ('debate', 'Debate'))
        self.assertEqual(len(store['editoriales']), 1)
        self.assertEqual(len(again['fuentes']), 2)

    def test_directory_names_are_never_duplicated(self):
        with self.assertRaises(PublisherError):
            make('ALFAGUARA')

    def test_untrusted_or_generic_names_and_hosts_are_refused(self):
        for bad in ('', 'Editorial', '<script>', 'x' * (NOMBRE_MAX + 1)):
            with self.subTest(bad=bad), self.assertRaises(PublisherError):
                make(bad)
        with self.assertRaises(PublisherError):
            make('Debate', source='https://example.com/libro')

    def test_bookshop_source_needs_the_maker_as_group(self):
        ttl = 'https://www.todostuslibros.com/libros/obra_978-84-00-00001-1'
        item, _ = make('SELLO NUEVO', source=ttl, group='Editorial Prueba Grupo')
        self.assertEqual(item['grupo'], 'Editorial Prueba Grupo')
        self.assertIn('todostuslibros', item['fuentes'][0]['titulo'])
        for group in ('', 'x'):
            with self.subTest(group=group), self.assertRaises(PublisherError):
                make('SELLO NUEVO', source=ttl, group=group)
        self.assertEqual(make('DEBATE', group='Otro')[0]['grupo'], make('DEBATE')[0]['grupo'])

    def test_group_is_cleaned_before_it_is_stored(self):
        ttl = 'https://www.todostuslibros.com/libros/obra_978-84-00-00001-1'
        with self.assertRaises(PublisherError):  # quien llama pone el sello si el fabricante no es un nombre
            make('SELLO NUEVO', source=ttl, group="document.documentElement.className = 'js';")
        for raw, want in (('﻿EDICIONES OBELISCO', 'EDICIONES OBELISCO'),
                          ('Nombre de la empresa: GRUPO ANAYA.', 'GRUPO ANAYA')):
            with self.subTest(raw=raw):
                self.assertEqual(make('SELLO NUEVO', source=ttl, group=raw)[0]['grupo'], want)
        self.assertEqual(clean_group('Publicacions de la Universitat de València'), 'Publicacions de la Universitat de València')
        for bad in ('<b>X</b>', 'a = b;', '_x', 'x' * 90):
            with self.subTest(bad=bad):
                self.assertEqual(clean_group(bad), '')

    def test_real_names_from_the_bookshop_are_accepted(self):
        # 15/12: 18 sellos confirmados por todostuslibros se quedaban sin ficha por el paréntesis, la forma
        # jurídica, las letras catalanas o la «/» del nombre.
        for raw, want in (('BLUME (Naturart)', 'Blume'),
                          ('Esdrújula Ediciones (2020)', 'Esdrújula Ediciones'),
                          ('PORTAL DERECHO, S.A. (IUSTEL)', 'Portal Derecho'),
                          ('Universitat Politècnica de València', 'Universitat Politècnica de València'),
                          ('Ed. Xavier Mollà i Revert', 'Ed. Xavier Mollà i Revert'),
                          ('Editorial Ledoria / Jesús Muñoz Romer', 'Editorial Ledoria / Jesús Muñoz Romer')):
            with self.subTest(raw=raw):
                self.assertEqual(make(raw)[0]['nombre'], want)
        for bad in ('(2020)', 'Sello_raro'):
            with self.subTest(bad=bad), self.assertRaises(PublisherError):
                make(bad)

    def test_slug_collision_with_directory_is_refused(self):
        with self.assertRaises(PublisherError):
            make('Grijalbo!', slugs={'grijalbo'}, names=set())

    def test_long_names_up_to_the_limit_are_accepted_with_a_truncated_unique_slug(self):
        # 16/12: «Editorial Universidad de Sevilla-Secretariado de Publicaciones» (>60) se rechazaba.
        names = ('Sociedad Científica Sanitaria Europea de Investigación y Divulgación Médica',
                 'Editorial Universidad de Sevilla-Secretariado de Publicaciones',
                 'Sociedad Científica Sanitaria Europea de Medicina Preventiva y Salud Pública, Sección Ibérica',
                 'Sociedad Científica Sanitaria Europea de Medicina Preventiva y Salud Pública, Sección Latina')
        store = {'schema_version': 1, 'editoriales': []}
        items = [make(name, store)[0] for name in names[:3]]
        for item, name in zip(items, names[:3]):
            self.assertGreater(len(name), 60)
            self.assertEqual(item['nombre'], display_name(name))
            self.assertLessEqual(len(item['slug']), SLUG_MAX)
            self.assertRegex(item['slug'], r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
        self.assertEqual(len({i['slug'] for i in items}), 3)
        # Dos nombres largos con el mismo inicio de slug no se funden en una ficha: el segundo se rechaza.
        a = 'Sociedad Científica Sanitaria Europea de Medicina Preventiva y Salud Pública Norte'
        b = 'Sociedad Científica Sanitaria Europea de Medicina Preventiva y Salud Pública Sur'
        store = {'schema_version': 1, 'editoriales': []}
        make(a, store)
        with self.assertRaises(PublisherError):
            make(b, store)

    def test_name_limit_is_shared_with_the_catalogue_contract(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('brc', ROOT / 'scripts' / 'build-reading-catalogue.py')
        source = spec.loader.get_source('brc')
        self.assertIn('PUBLISHER_NAME_MAX', source)
        self.assertNotIn("len(p['nombre']) <= 60", source)


if __name__ == '__main__':
    unittest.main()
