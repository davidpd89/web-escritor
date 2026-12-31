"""«Por dónde empezar» en la ficha de libro (David, 23/12): qué leer primero de la saga o del autor de este libro.

Contrato:
- solo sale con datos que lo sostienen: el orden de la saga (texto propio del autor confirmado por Amazon o por el
  catálogo, o la serie de Amazon con página y su libro 1) o dos o más obras del autor con START_MIN_VOTES
  valoraciones o más en data/reading-amazon-audit.json; sin ellos la ficha no lleva el bloque;
- nunca recomienda empezar por una entrega intermedia ni declara ganador con la nota empatada;
- si la saga propia y Amazon dan posiciones distintas, no se dice nada;
- el bloque usa el diseño del «Por dónde empezar» de las páginas de autor y va antes de los relacionados.
Libros sintéticos (nada del catálogo).
"""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogue_builder_por_donde_empezar', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
TEMPLATE = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
HOY = '2026-12-20'
AUTORA = {'nombre': 'Autora Sintética', 'slug': 'autora-sintetica'}


def ficha(n, titulo, autores=('Autora Sintética',), saga=None, **extra):
    isbn = f'979109999{n:04d}'
    b = {'id': 'isbn-' + isbn, 'slug': builder.slugify(titulo) + '-' + isbn, 'titulo': titulo, 'autores': list(autores),
         'estado': 'publicado', 'edicion': 'Tapa blanda · Sello Sintético', 'editorial': 'Sello Sintético',
         'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2020-03-01', 'fecha_actualizacion': HOY, 'idioma': 'es',
         'isbn13': isbn, 'descripcion_breve': 'Descripción sintética. ' * 4,
         'portada_local': f'/assets/reading-covers/{isbn}.webp', 'portada_ancho': 120, 'portada_alto': 180, 'numero_paginas': 200}
    if saga:
        b['saga_amazon'] = {'nombre': saga[0], 'numero': saga[1]}
    b.update(extra)
    return b


class PorDondeEmpezarTest(unittest.TestCase):
    def setUp(self):
        builder.WORK_EDITIONS.clear()
        builder.WORK_OF.clear()
        builder.AUTHOR_TEXTS.clear()

    tearDown = setUp

    def block(self, books, b, ratings=None, authors=(AUTORA,)):
        data = {'libros': books, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'audit_ratings', lambda root=None: ratings or {}):
            return builder.start_reading(data, b, list(authors))

    def test_amazon_saga_points_to_book_one(self):
        books = [ficha(1, 'El faro 1', saga=('El faro', 1)), ficha(2, 'El faro 2', saga=('El faro', 2)), ficha(3, 'El faro 3', saga=('El faro', 3))]
        html = self.block(books, books[2])
        self.assertIn('<summary>¿Por dónde empezar?</summary>', html)
        self.assertIn('href="' + builder.url(books[0]) + '"', html)
        self.assertIn('Es el libro 1 de la saga «El faro»; este es el libro 3.', html)
        self.assertIn('puedes empezar por aquí', self.block(books, books[0]))

    def test_amazon_saga_without_book_one_says_nothing(self):
        books = [ficha(1, 'El faro 2', saga=('El faro', 2)), ficha(2, 'El faro 3', saga=('El faro', 3)), ficha(3, 'El faro 4', saga=('El faro', 4))]
        self.assertEqual(self.block(books, books[1]), '')

    def test_single_book_without_data_has_no_block(self):
        b = ficha(1, 'Novela suelta')
        self.assertEqual(self.block([b], b, {b['id']: (4.8, 900)}), '')
        data = {'libros': [b], 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda: []):
            self.assertNotIn('¿Por dónde empezar?', builder.render_book(data, b, TEMPLATE))

    def test_author_best_rated_with_enough_votes(self):
        books = [ficha(1, 'Primera novela'), ficha(2, 'Segunda novela'), ficha(3, 'Tercera novela')]
        ratings = {books[0]['id']: (4.2, 300), books[1]['id']: (4.7, 120), books[2]['id']: (5.0, 3)}  # 3 votos no cuentan
        html = self.block(books, books[0], ratings)
        self.assertIn('href="' + builder.url(books[1]) + '"', html)
        self.assertIn(f'De los 2 libros de Autora Sintética en el catálogo con {builder.START_MIN_VOTES} valoraciones o más en Amazon, es el de nota más alta.', html)
        self.assertIn('buen libro para empezar', self.block(books, books[1], ratings))

    def test_author_tie_or_single_rated_work_says_nothing(self):
        books = [ficha(1, 'Primera novela'), ficha(2, 'Segunda novela')]
        self.assertEqual(self.block(books, books[0], {books[0]['id']: (4.5, 300), books[1]['id']: (4.5, 80)}), '')
        self.assertEqual(self.block(books, books[0], {books[0]['id']: (4.5, 300), books[1]['id']: (4.9, 5)}), '')

    def test_author_never_recommends_a_middle_volume(self):
        books = [ficha(1, 'Solo un juego más (Hockey 1)'), ficha(2, 'Solo un beso más (Hockey 2)'), ficha(3, 'Otra historia')]
        ratings = {books[0]['id']: (4.1, 300), books[1]['id']: (4.9, 300), books[2]['id']: (4.4, 300)}
        html = self.block(books, books[0], ratings)
        self.assertNotIn(builder.url(books[1]), html)
        self.assertIn('href="' + builder.url(books[2]) + '"', html)

    def test_collective_authorship_has_no_author_entry(self):
        books = [ficha(1, 'Antología uno', autores=('Varios autores',)), ficha(2, 'Antología dos', autores=('Varios autores',))]
        self.assertEqual(self.block(books, books[0], {books[0]['id']: (4.1, 300), books[1]['id']: (4.9, 300)}), '')

    def test_own_saga_needs_confirmation(self):
        saga = {'nombre': 'Trilogía del río', 'libros': ['El río', 'La orilla', 'El mar']}
        builder.AUTHOR_TEXTS['autora-sintetica'] = {'sagas': [saga]}
        orilla = ficha(2, 'La orilla')
        self.assertEqual(self.block([orilla], orilla), '')  # ni el primero en el catálogo ni número de Amazon
        confirmed = ficha(3, 'La orilla', saga=('Trilogía del río', 2))
        # «Las fuerzas contrarias» (29/12/2026): nombraba el primero de la saga sin decir que no tiene ficha
        self.assertIn('Es el primer libro de la saga «Trilogía del río», aunque todavía no tiene ficha en este catálogo; este es el 2.º en el orden de lectura.',
                      self.block([confirmed], confirmed))
        rio = ficha(1, 'El río')
        html = self.block([rio, orilla], orilla)
        self.assertIn('Es el primer libro de la saga «Trilogía del río»; este es el 2.º en el orden de lectura.', html)
        self.assertIn('href="' + builder.url(rio) + '"', html)
        self.assertIn('puedes empezar por aquí', self.block([rio, orilla], rio))
        self.assertEqual(self.block([rio], rio), '')  # sin otro tomo en el catálogo ni número de Amazon
        disagree = ficha(4, 'La orilla', saga=('Trilogía del río', 3))
        self.assertEqual(self.block([rio, disagree], disagree), '')

    def sagas(self, books, libros):
        builder.AUTHOR_TEXTS['autora-sintetica'] = {'sagas': [{'nombre': 'El faro', 'libros': libros}]}
        data = {'libros': books, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda root=None: [AUTORA]):
            return {s['nombre']: [(x['numero'], [e['id'] for e in x['ediciones']]) for x in s['entregas']] for s in builder.amazon_sagas(data)}

    def test_la_pagina_de_la_saga_no_niega_un_libro_que_la_ficha_numera(self):
        # «Nadie vale más que otro» (Bevilacqua, 4): Amazon no le pone número y la página decía que el 4 no está en el catálogo
        faro = [ficha(n, f'El faro {n}', saga=('El faro', n)) for n in (1, 2, 4)]
        lista = ['El faro 1', 'El faro 2', 'La niebla', 'El faro 4']
        niebla, bolsillo = ficha(5, 'La niebla'), ficha(6, 'La niebla (Bolsillo)', fecha_publicacion='2021-03-01')
        entregas = dict(self.sagas([*faro, niebla, bolsillo], lista)['El faro'])
        self.assertEqual(sorted(entregas), [1, 2, 3, 4])
        self.assertEqual(entregas[3], [bolsillo['id'], niebla['id']])  # sus ediciones, juntas y la última delante

    def test_callar_un_numero_no_borra_la_pagina(self):
        # «Shetland» o «Nate el Grande»: el número de los últimos era supuesto; al callarlo se quedaban con dos y sin página
        faro = [ficha(1, 'La llegada', saga=('El faro', 1)), ficha(2, 'La tormenta', saga=('El faro', 2))]
        libros = [*faro, ficha(3, 'La niebla'), ficha(4, 'La marea')]
        lista = ['La llegada', 'La tormenta', 'La niebla', 'La marea']
        self.assertEqual(self.sagas(libros, lista)['El faro'], [(1, [libros[0]['id']]), (2, [libros[1]['id']]), (None, [libros[2]['id']]), (None, [libros[3]['id']])])
        data = {'libros': libros, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda root=None: [AUTORA]), \
                mock.patch.object(builder, 'audit_ratings', lambda root=None: {}):
            saga = builder.amazon_sagas(data)[0]
            pagina = builder.render_saga(saga, data, TEMPLATE)
            fichas = ' '.join(builder.render_book(data, b, TEMPLATE) for b in libros)
        self.assertEqual(pagina.count('Número sin confirmar'), 2)
        self.assertIn('ese número no consta', pagina)
        for html in (pagina, fichas):
            self.assertNotRegex(html, r'[Ll]ibro None|número None|[Ll]ibro [34] de la saga')
        self.assertNotIn('No están en el catálogo los libros', pagina)
        self.assertNotIn('por su número de tomo', pagina)
        self.assertNotIn('orden de lectura completo', fichas)

    def test_una_lista_sin_ningun_numero_declarado_no_gana_pagina(self):
        libros = [ficha(n, t) for n, t in enumerate(('La llegada', 'La tormenta', 'La niebla'), 1)]
        self.assertEqual(self.sagas(libros, [b['titulo'] for b in libros]), {})

    def test_un_hueco_no_se_rellena_sin_numero_seguro(self):
        faro = [ficha(n, f'El faro {n}', saga=('El faro', n)) for n in (1, 2, 5)]
        lista = ['El faro 1', 'El faro 2', 'La niebla', 'El faro 5']  # la niebla puede ser el 3 o el 4
        self.assertEqual([n for n, _ in self.sagas([*faro, ficha(6, 'La niebla')], lista)['El faro']], [1, 2, 5])
        seguro = ['El faro 1', 'El faro 2', 'La niebla', 'La marea', 'El faro 5']
        ingles = ficha(7, 'La marea', idioma='en')
        ajeno = ficha(8, 'La niebla', autores=('Otra Persona',))
        self.assertEqual([n for n, _ in self.sagas([*faro, ingles, ajeno], seguro)['El faro']], [1, 2, 5])

    def test_block_in_the_questions_at_the_end(self):
        books = [ficha(1, 'El faro 1', saga=('El faro', 1)), ficha(2, 'El faro 2', saga=('El faro', 2)), ficha(3, 'El faro 3', saga=('El faro', 3))]
        data = {'libros': books, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda: []), \
                mock.patch.object(builder, 'audit_ratings', lambda root=None: {}):
            html = builder.render_book(data, books[1], TEMPLATE)
        self.assertEqual(html.count('¿Por dónde empezar?</summary>'), 1)
        self.assertIn('<ol class="catalogue-author-start bk-motivos">', html)
        self.assertLess(html.index('id="book-faq"'), html.index('¿Por dónde empezar?</summary>'))

    def test_real_audit_file_is_read(self):
        ratings = builder.audit_ratings()
        self.assertTrue(ratings)
        self.assertTrue(all(1 <= s <= 5 and n > 0 for s, n in ratings.values()))


if __name__ == '__main__':
    unittest.main()
