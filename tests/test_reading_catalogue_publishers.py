"""Sellos del catálogo fuera del directorio de manuscritos; sin red."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_catalogue_publishers import PublisherError, catalogue_publisher, directory_slug_by_key, clean_group, display_name, slugify, NOMBRE_MAX, SLUG_MAX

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

    def test_misma_editorial_con_otra_grafia_es_un_solo_sello(self):
        # 23/12: «Editorial Planeta», «PLANETA» y «Planeta, S.A.» son el mismo sello (publisher_key, como la carga).
        first, store = make('Editorial Planeta')
        for i, other in enumerate(('PLANETA', 'Planeta, S.A.', 'Ediciones Planeta'), start=2):
            with self.subTest(other=other):
                again, _ = make(other, store, source=SOURCE.replace('/1-libro', f'/{i}-libro'))
                self.assertIs(again, first)
        self.assertEqual(len(store['editoriales']), 1)
        self.assertEqual(len(first['fuentes']), 4)

    def test_otra_grafia_de_un_sello_del_directorio_no_crea_ficha(self):
        # «Maeva Ediciones» se creó junto a «Ediciones Maeva» del directorio (medido el 23/12): la clave lo impide.
        with self.assertRaises(PublisherError):
            make('Maeva Ediciones', names={'ediciones maeva'})
        with self.assertRaises(PublisherError):
            make('GRIJALBO COMERCIAL, S.A.')

    def test_sellos_distintos_con_nombre_parecido_siguen_aparte(self):
        _, store = make('Libros del Asteroide')
        make('Asteroide Press', store)
        self.assertEqual(len(store['editoriales']), 2)

    def test_la_ingesta_enlaza_otra_grafia_al_sello_del_directorio(self):
        # Lo que catalogue_publisher ya no crea, la ingesta lo enlaza al sello del directorio (23/12).
        records = [{'slug': 'maeva', 'name': 'Ediciones Maeva'}, {'slug': 'planeta', 'name': 'Planeta', 'aliases': ['Editorial Planeta']},
                   {'slug': 'planeta-comic', 'name': 'Planeta Cómic'}]
        self.assertEqual(directory_slug_by_key('Maeva Ediciones', records), 'maeva')
        self.assertEqual(directory_slug_by_key('PLANETA, S.A.', records), 'planeta')
        self.assertEqual(directory_slug_by_key('Planeta Comic', records), 'planeta-comic')
        self.assertIsNone(directory_slug_by_key('Libros del Asteroide', records))
        self.assertIsNone(directory_slug_by_key('Editorial', records))  # sin nada propio no casa con nadie

    def test_sin_enlace_por_clave_si_es_ambigua_o_esta_desactivada(self):
        self.assertIsNone(directory_slug_by_key('Maeva', [{'slug': 'maeva', 'name': 'Ediciones Maeva'}, {'slug': 'maeva-2', 'name': 'Maeva Editorial'}]))
        self.assertIsNone(directory_slug_by_key('Maeva', [{'slug': 'maeva', 'name': 'Ediciones Maeva', 'enabled': False}]))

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

    def test_group_with_mojibake_is_restored(self):
        """24/12: «KÃ³kinos» (UTF-8 leído como Windows-1252) llegó a la ficha del sello y al listado de editoriales."""
        self.assertEqual(clean_group('KÃ³kinos'), 'Kókinos')
        ttl = 'https://www.todostuslibros.com/libros/obra_978-84-00-00001-1'
        self.assertEqual(make('SELLO NUEVO', source=ttl, group='EdiciÃ³n Ãšnica')[0]['grupo'], 'Edición Única')

    def test_stored_publishers_have_no_mojibake(self):
        import json
        from reading_titles import MOJIBAKE
        store = json.loads((ROOT / 'data' / 'reading-publishers.json').read_text(encoding='utf-8'))
        bad = [(p['slug'], field) for p in store['editoriales'] for field in ('nombre', 'grupo') if MOJIBAKE.search(p[field])]
        self.assertEqual(bad, [])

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

    def test_siglas_con_ampersand_o_puntos_conservan_mayusculas(self):
        self.assertEqual(display_name('A&V PUBLISHING'), 'A&V Publishing')
        self.assertEqual(display_name('EDITORIAL ULTRAMARINA C&D'), 'Editorial Ultramarina C&D')
        self.assertEqual(display_name('J.M. BOSCH EDITOR'), 'J.M. Bosch Editor')
        self.assertEqual(display_name('LIBERLIBRO.COM'), 'Liberlibro.com')
        self.assertEqual(display_name('PLAZA & JANÉS'), 'Plaza & Janés')

    def test_nombre_solo_de_oficio_o_de_autoedicion_no_crea_ficha(self):
        # 25/12 (auditoría como lector de editoriales): «Autoedición» tenía ficha con libros de autores distintos.
        for name in ('Ediciones', 'EDITORES', 'Publishing', 'Libros', 'Autoedición', 'Edición de autor',
                     'Independently Published', 'Self-published'):
            with self.subTest(name=name), self.assertRaises(PublisherError):
                make(name)
        # Las empresas de autoedición y los sellos con una palabra propia siguen entrando.
        for name in ('Letrame', 'Ediciones B', 'Libros del Asteroide', 'Hoaki Books'):
            with self.subTest(name=name):
                self.assertTrue(make(name)[0]['slug'])

    def test_razon_social_dominio_y_cero_pegado_no_entran_en_el_nombre(self):
        """27/12: «Conais Gestión, S.a.l.», «Docecalles.com», «Liberlibro.com A.c.» o «…Bernal0» eran nombres de ficha."""
        ttl = 'https://www.todostuslibros.com/libros/x_978-84-1-111111-1'
        casos = [('Conais Gestión, S.a.l.', 'Conais Gestión, S.a.l.', 'Conais Gestión', 'Conais Gestión'),
                 ('Librooks Barcelona S.l.l.', 'Librooks', 'Librooks Barcelona', 'Librooks'),
                 ('Fandogamia Editorial, C.b.', 'Fandogamia Editorial, C.b.', 'Fandogamia Editorial', 'Fandogamia Editorial'),
                 ('Liberlibro.com A.c.', 'Liberlibro.com A.c.', 'Liberlibro', 'Liberlibro'),
                 ('Docecalles.com', 'Doce Calles', 'Doce Calles', 'Doce Calles'),
                 ('Www.siglantana.com', 'Editorial Siglantana', 'Editorial Siglantana', 'Editorial Siglantana'),
                 ('Editorial Masonica.es', 'Editorial Masonica.es', 'Editorial Masonica', 'Editorial Masonica'),
                 ('María del Carmen Bengoechea Bernal0', 'María del Carmen Bengoechea Bernal0',
                  'María del Carmen Bengoechea Bernal', 'María del Carmen Bengoechea Bernal'),
                 ('Lefebvre-El Derecho, S.A.0', 'Lefebvre-El Derecho', 'Lefebvre-El Derecho', 'Lefebvre-El Derecho'),
                 ('A Fin de Cuentos Editorial', 'MiEditorial A fin de cuentos editorial', 'A Fin de Cuentos Editorial',
                  'A Fin de Cuentos Editorial')]
        for raw, group, nombre, grupo in casos:
            with self.subTest(raw=raw):
                item, _ = make(raw, source=ttl, group=group)
                self.assertEqual((item['nombre'], item['grupo']), (nombre, grupo))
        # Siglas y cifras que son nombre se quedan: «Cp67», «Hgn3», «Revista 5w»; «S.A.C.S.» no es forma jurídica.
        for raw in ('Cp67', 'Revista 5w', 'Editorial Independiente S.A.C.S.'):
            with self.subTest(raw=raw):
                self.assertEqual(make(raw, source=ttl, group=raw)[0]['nombre'], raw)

    def test_clave_no_junta_un_dominio_con_otro_sello(self):
        """«Edita.es» (CEP i Nansa, 979-13-991006) y «Editorial Edita» (979-13-88539) son dos sellos."""
        from reading_catalogue_publishers import publisher_key
        self.assertNotEqual(publisher_key('Edita.es'), publisher_key('Editorial Edita'))
        self.assertEqual(publisher_key('Ediciones Camelot0'), publisher_key('Ediciones Camelot'))
        self.assertEqual(publisher_key('Conais Gestión, S.a.l.'), publisher_key('Conais Gestión'))

    def test_rotulos_del_fabricante_no_son_grupo(self):
        """«MiEditorial (Atención al usuario)» es el contacto de la plataforma, no la empresa (ficha de 978-84-19684-59-2)."""
        self.assertEqual(clean_group('MiEditorial'), '')
        self.assertEqual(clean_group('MiEditorial (At. al usuario)'), '')
        self.assertEqual(clean_group('MiEditorial A fin de cuentos editorial'), 'A fin de cuentos editorial')
        self.assertEqual(clean_group('Normativa de seguridad - Ediciones Morata'), 'Ediciones Morata')
        self.assertEqual(clean_group('Seguridad del producto - Antonio Ramos Alves'), 'Antonio Ramos Alves')
        self.assertEqual(clean_group('Contacta Con La Editorial Betagarri Liburuak'), 'Betagarri Liburuak')
        self.assertEqual(clean_group('GRUPO EDITORIAL LUIS VIVES, Experiencia del cliente.'), 'GRUPO EDITORIAL LUIS VIVES')
        self.assertEqual(clean_group('Editorial'), '')
        self.assertEqual(clean_group('Grupo Planeta'), 'Grupo Planeta')

    def test_mayuscula_tras_guion_se_respeta(self):
        self.assertEqual(display_name('LEFEBVRE-EL DERECHO'), 'Lefebvre-El Derecho')
        self.assertEqual(display_name('Ra-ma'), 'Ra-ma')


if __name__ == '__main__':
    unittest.main()
