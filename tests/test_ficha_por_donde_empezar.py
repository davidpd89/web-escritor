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
        self.assertIn('<h2 id="por-donde-empezar">Por dónde empezar</h2>', html)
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
            self.assertNotIn('por-donde-empezar', builder.render_book(data, b, TEMPLATE))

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
        self.assertIn('Es el primer libro de la saga «Trilogía del río»; este es el 2.º en el orden de lectura.', self.block([confirmed], confirmed))
        rio = ficha(1, 'El río')
        html = self.block([rio, orilla], orilla)
        self.assertIn('href="' + builder.url(rio) + '"', html)
        self.assertIn('puedes empezar por aquí', self.block([rio, orilla], rio))
        self.assertEqual(self.block([rio], rio), '')  # sin otro tomo en el catálogo ni número de Amazon
        disagree = ficha(4, 'La orilla', saga=('Trilogía del río', 3))
        self.assertEqual(self.block([rio, disagree], disagree), '')

    def test_block_in_book_page_before_related(self):
        books = [ficha(1, 'El faro 1', saga=('El faro', 1)), ficha(2, 'El faro 2', saga=('El faro', 2)), ficha(3, 'El faro 3', saga=('El faro', 3))]
        data = {'libros': books, 'libro_categorias': [], 'categorias': []}
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'author_records', lambda: []), \
                mock.patch.object(builder, 'audit_ratings', lambda root=None: {}):
            html = builder.render_book(data, books[1], TEMPLATE)
        self.assertEqual(html.count('class="catalogue-book-start"'), 1)
        self.assertIn('<ol class="catalogue-author-start">', html)
        related = html.find('class="catalogue-related"')
        self.assertTrue(related == -1 or html.find('catalogue-book-start') < related)

    def test_real_audit_file_is_read(self):
        ratings = builder.audit_ratings()
        self.assertTrue(ratings)
        self.assertTrue(all(1 <= s <= 5 and n > 0 for s, n in ratings.values()))


if __name__ == '__main__':
    unittest.main()
