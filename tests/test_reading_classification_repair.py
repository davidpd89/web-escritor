"""Clasificación de las cargas de Amazon: no-libros fuera, etiquetas de nodo fuera y género para todo publicado.

Origen: carga del 2026-11-13 (Nacho con nutrición, «Madrid siglo 21» sin género, «Watashi no nihongo» y
«Sorry! But I Am With Hurry» como ensayo). Sin red: datos sintéticos y el catálogo del repositorio."""
import copy
import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_quarantine as q  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_amazon_market import item_non_reading  # noqa: E402
from reading_taxonomy import (FALLBACK_GENRES, READER_TYPES, GenreFallback, collection_genre,  # noqa: E402
                              non_reading_reason, repair_classification)  # noqa: E402
from reading_taxonomy import AMAZON_SOURCE, FICTION_GENRES, NON_FICTION_GENRES  # noqa: E402

DATA = catalogue_store.load(ROOT / q.CATALOGUE)
BOOKS = {b['id']: b for b in DATA['libros']}
NACHO, MADRID, CONSPIRACY = 'isbn-9788419913982', 'isbn-9788449602122', 'isbn-9791388204272'
WATASHI, SORRY, MYSTERY = 'isbn-9788419441928', 'isbn-9788495794161', 'isbn-9788425375989'


def labels(data):
    found = {}
    for rel in data['libro_categorias']:
        found.setdefault(rel['libro_id'], set()).add(rel['categoria_id'])
    return found


class NonReadingTests(unittest.TestCase):
    def test_titles_that_are_not_reading(self):
        for title in ('Libro para colorear de dinosaurios', 'Agenda escolar 2027', 'Pegatinas de animales',
                      'Cuaderno de vacaciones 3.º primaria', 'Aprende japonés en 30 días', 'Calendario de Adviento',
                      'Libro de actividades del mar', 'Diario de 5 años'):
            with self.subTest(title):
                self.assertTrue(non_reading_reason(title))

    def test_reading_titles_with_risky_words_stay(self):
        for title in ('Misterio en la noche de Reyes', 'La libreta de Dani', 'Hasta que el calendario nos separe',
                      'Cuaderno blanco', 'El cuaderno de Maya', 'La agenda oculta del rey',
                      'Agenda España: Políticas y reformas económicas en el nuevo ciclo (Sociedad actual)',
                      'Cuaderno de Tormentas', 'El calendario de los muertos'):
            with self.subTest(title):
                self.assertIsNone(non_reading_reason(title))

    def test_language_learning_node_without_a_telling_title(self):
        self.assertEqual(non_reading_reason('Sorry! But I Am With Hurry', ['Aprendizaje y enseñanza de idiomas']),
                         'método de idiomas')
        self.assertIsNone(non_reading_reason('Sorry! But I Am With Hurry', ['Lingüística', 'Libros']))

    def test_price_sweep_reads_nodes_only_of_the_printed_edition(self):
        book = {'id': 'x', 'isbn13': '9788495794161', 'asins_amazon': {'8495794160': 'tapa-blanda'}}
        node = {'displayName': 'Inglés', 'ancestor': {'contextFreeName': 'Aprendizaje y enseñanza de idiomas'}}
        payload = {'itemsResult': {'items': [{'asin': '8495794160', 'browseNodeInfo': {'browseNodes': [node]}}]}}
        with unittest.mock.patch('reading_amazon_market.price_asins', return_value={'8495794160': 'tapa-blanda'}):
            self.assertEqual(item_non_reading(book, payload), 'método de idiomas')
        with unittest.mock.patch('reading_amazon_market.price_asins', return_value={'8495794160': 'ebook'}):
            self.assertIsNone(item_non_reading(book, payload))
        with unittest.mock.patch('reading_amazon_market.price_asins', return_value={'OTRO': 'tapa-blanda'}):
            self.assertIsNone(item_non_reading(book, payload))


class CollectionGenreTests(unittest.TestCase):
    def test_amazon_collection_in_brackets_gives_the_genre(self):
        for title, genre in (('Los crímenes de Encina Rota (Alfaguara Negra)', 'misterio-y-thriller'),
                             ('La tormenta (Novela)', 'narrativa'), ('Estación Damasco (Best Seller | Ficción)', 'narrativa'),
                             ('¿Qué es una familia? (ÁLBUMES ILUSTRADOS)', 'infantil'),
                             ('Muchos, muchos animales (Otros Infantil)', 'infantil'),
                             ('Atlas de las cosas que vibran (ESPASAesPOESÍA)', 'poesia'),
                             ('Salamanca contada a los niños (Monumentos y ciudades)', 'infantil'),
                             ('Murdle JUNIOR 3 - Caso casi imposible', 'infantil'),
                             ('La maldición del amor verdadero (#Fantasy)', 'fantasia'),
                             ('Asesinato en la Casa Rosa (Los crímenes de Loeiro 1)', 'misterio-y-thriller')):
            with self.subTest(title):
                self.assertEqual(collection_genre(title), genre)

    def test_words_outside_the_collection_do_not_classify(self):
        for title in ('Forjando la Edad Media', 'CRUSH 1 - Un secreto llamado tú (Montena)',
                      'La novela de mi vida', 'Ficciones de la ciudad', 'La biblia del football (Ya lo sé)'):
            with self.subTest(title):
                self.assertIsNone(collection_genre(title))


class RepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = copy.deepcopy(DATA)
        q.repair_retire_non_reading(cls.data['libros'], ROOT, '2026-11-13')
        repair_classification(cls.data, '2026-11-13')
        cls.by_book = labels(cls.data)

    def test_nodes_no_longer_tag_a_childrens_fantasy_as_nutrition(self):
        self.assertTrue({'fantasia', 'infantil'} <= self.by_book[NACHO])
        self.assertFalse({'nutricion-y-bienestar', 'ciencia-ficcion'} & self.by_book[NACHO])

    def test_theme_gives_its_genre(self):
        self.assertIn('arte-y-diseno', self.by_book[MADRID])

    def test_no_genre_is_invented_from_a_title_word(self):
        self.assertNotIn('politica-y-actualidad', self.by_book.get(CONSPIRACY, set()))
        self.assertTrue(self.by_book.get(CONSPIRACY), 'conserva sus etiquetas aunque no haya género')

    def test_non_reading_titles_are_retired_and_novels_stay(self):
        state = {b['id']: b['estado'] for b in self.data['libros']}
        self.assertEqual(state[WATASHI], 'borrador')
        self.assertEqual(state[MYSTERY], 'publicado')

    def test_flag_from_the_price_sweep_retires(self):
        books = [{'id': SORRY, 'titulo': 'Sorry! But I Am With Hurry', 'estado': 'publicado',
                  'no_lectura': 'método de idiomas'}]
        self.assertEqual(q.repair_retire_non_reading(books, ROOT, '2026-11-13'), 1)
        self.assertEqual(books[0]['estado'], 'borrador')

    def test_price_sweep_flag_is_consumed_not_persisted(self):
        # `no_lectura` es transitorio del barrido; si queda en el libro, validate() lanza «campos
        # desconocidos» (sync 43549972461). La reparación lo retira aunque el libro no se retire.
        books = [{'id': SORRY, 'titulo': 'Sorry! But I Am With Hurry', 'estado': 'borrador',
                  'no_lectura': 'método de idiomas'}]
        q.repair_retire_non_reading(books, ROOT, '2026-11-13')
        self.assertNotIn('no_lectura', books[0])

    def test_unknown_field_error_names_the_book(self):
        # Un campo colado (p. ej. no_lectura) debe nombrar su libro para que la cuarentena lo aparte
        # en vez de tumbar el lote con un error sin dueño (el fallo no tenía dueño).
        data = copy.deepcopy(DATA)
        book = next(b for b in data['libros'] if b['estado'] == 'publicado')
        book['no_lectura'] = 'método de idiomas'
        with self.assertRaises(q.build.ValidationError) as cm:
            q.build.validate(data, ROOT)
        self.assertEqual(q.owner(cm.exception, data), book['id'])

    def test_retired_book_keeps_no_price(self):
        offer = {'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/X', 'precio_centimos': 1795,
                 'precio_referencia_centimos': 1890}
        books = [{'id': SORRY, 'titulo': 'Cuaderno de actividades', 'estado': 'publicado', 'no_lectura': 'actividades',
                  'formatos_compra': [offer]}]
        q.repair_retire_non_reading(books, ROOT, '2026-11-13')
        self.assertEqual(books[0]['formatos_compra'], [{'formato': 'tapa-blanda', 'url': 'https://www.amazon.es/dp/X'}])

    def test_no_published_book_is_left_without_labels(self):
        before = labels(DATA)
        for book in self.data['libros']:
            if book['estado'] == 'publicado' and before.get(book['id']):
                with self.subTest(book['id']):
                    self.assertTrue(self.by_book.get(book['id']))

    def test_no_published_book_loses_what_tells_the_reader_what_it_is(self):
        # «Para quién» (y la ficha) necesita género, temática, época o edad; «edición especial» no le dice nada.
        reader = {c['id'] for c in self.data['categorias'] if c.get('activa', True) and c['tipo'] in READER_TYPES}
        before = labels(DATA)
        for book in self.data['libros']:
            if book['estado'] == 'publicado' and before.get(book['id'], set()) & reader:
                with self.subTest(book['id']):
                    self.assertTrue(self.by_book.get(book['id'], set()) & reader)

    def test_fallback_genres_are_active_categories(self):
        cats = {c['id']: c for c in self.data['categorias']}
        for genre in set(FALLBACK_GENRES) & {c for s in self.by_book.values() for c in s}:
            self.assertEqual(cats[genre]['tipo'], 'genero')
            self.assertTrue(cats[genre].get('activa', True))

    def test_repair_is_idempotent(self):
        again = copy.deepcopy(self.data)
        q.repair_retire_non_reading(again['libros'], ROOT, '2026-11-14')
        repair_classification(again, '2026-11-14')
        self.assertEqual(labels(again), self.by_book)
        self.assertEqual([b['estado'] for b in again['libros']], [b['estado'] for b in self.data['libros']])

    def test_retired_book_page_is_dropped(self):
        slug = next(b['slug'] for b in self.data['libros'] if b['id'] == WATASHI)
        pages = q.retired_pages(self.data, ROOT)
        if (ROOT / f'recomendaciones/libros/{slug}/index.html').exists():
            self.assertIn(f'recomendaciones/libros/{slug}/index.html', pages)
        live = {b['slug'] for b in self.data['libros'] if b['estado'] == 'publicado'}
        self.assertFalse([p for p in pages if p.startswith('recomendaciones/libros/') and p.split('/')[2] in live])


class RetiradosDeLaWebTests(unittest.TestCase):
    """Un libro con el título provisional sigue 'publicado' en los datos pero no tiene página: la suya se quita (27/12)."""

    def test_sin_sitio_en_la_web_pierde_su_ficha(self):
        libros = [{'id': s, 'slug': s, 'estado': 'publicado', 'titulo': 'Untitled4687' if s == 'fuera' else s, 'autores': [], 'editorial': 'Sello',
                   'portada': f'/assets/images/{s}.webp'} for s in ('dentro', 'fuera')]
        with tempfile.TemporaryDirectory() as tmp:
            for s in ('dentro', 'fuera'):
                ficha = Path(tmp) / f'recomendaciones/libros/{s}/index.html'
                ficha.parent.mkdir(parents=True)
                ficha.write_text('x', encoding='utf-8')
            with mock.patch.object(q.build, 'author_records', return_value=[]), \
                    mock.patch.object(q.build, 'all_publisher_records', return_value=[]):
                self.assertEqual(q.retired_pages({'libros': libros}, Path(tmp)), ['recomendaciones/libros/fuera/index.html'])


class FallbackSignalTests(unittest.TestCase):
    CATS = [{'id': 'fantasia', 'tipo': 'genero'}, {'id': 'misterio-y-thriller', 'tipo': 'genero'},
            {'id': 'edicion-especial', 'tipo': 'formato'}]

    def catalogue(self, own):
        books = [{'id': f'b{i}', 'estado': 'publicado', 'autores': [author], 'editorial': 'Sello'}
                 for i, author in enumerate(own)]
        return {'categorias': self.CATS, 'libros': books}, {f'b{i}': {g} for i, g in enumerate(own.values())}

    def test_author_genre_comes_before_the_publisher(self):
        cat, by_book = self.catalogue({'Ana': 'fantasia'})
        cat['libros'] += [{'id': 'b9', 'estado': 'publicado', 'autores': ['Ana'], 'editorial': 'Otro'}]
        by_book['b9'] = {'fantasia'}
        for i in range(3):
            cat['libros'].append({'id': f'm{i}', 'estado': 'publicado', 'autores': [f'X{i}'], 'editorial': 'Sello'})
            by_book[f'm{i}'] = {'misterio-y-thriller'}
        fallback = GenreFallback(cat, by_book)
        self.assertEqual(fallback.pick({'autores': ['Ana'], 'editorial': 'Sello', 'titulo': 'Nueva'}, set()), 'fantasia')
        self.assertEqual(fallback.pick({'autores': ['Luis'], 'editorial': 'Sello', 'titulo': 'Nueva'}, set()),
                         'misterio-y-thriller')

    def test_one_title_of_the_author_is_not_enough(self):
        cat, by_book = self.catalogue({'Ana': 'fantasia'})
        self.assertIsNone(GenreFallback(cat, by_book).pick({'autores': ['Ana'], 'editorial': 'Otro', 'titulo': 'X'}, set()))

    def test_format_label_does_not_count_as_telling_the_reader(self):
        cat, by_book = self.catalogue({})
        fallback = GenreFallback(cat, by_book)
        self.assertNotIn('edicion-especial', fallback.reader)
        self.assertIn('fantasia', fallback.reader)


class RetiredRegistryTests(unittest.TestCase):
    """Una ficha retirada sigue declarada (deprecated): si no, el mapa del sitio pierde un destino sin explicación."""

    def test_retired_pages_stay_declared_and_live_ones_win(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('build_reading', ROOT / 'scripts/build-reading-catalogue.py')
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        old = [{'id': 'reading-book-a', 'url': '/a/', 'sourceFile': 'a/index.html'},
               {'id': 'reading-author-b', 'url': '/b/', 'sourceFile': 'b/index.html'},
               {'id': 'reading-book-c', 'url': '/c/', 'sourceFile': 'c/index.html'},
               {'id': 'reading-page-9', 'url': '/p/9/', 'sourceFile': 'p/9/index.html'}]
        gone = build.retired_entries(old, [{'id': 'reading-book-c'}])
        self.assertEqual([e['id'] for e in gone], ['reading-book-a', 'reading-author-b'])
        for entry in gone:
            self.assertEqual((entry['status'], entry['searchIndex'], entry['sitemap'], entry['sourceFile']),
                             ('deprecated', False, False, ''))
        self.assertEqual(build.retired_entries(gone, []), gone, 'sigue declarada en las cargas siguientes')

class JuvenileAudienceTests(unittest.TestCase):
    """«Libros juveniles» es un público, no la novela juvenil: el «Manifiesto comunista» de Amazon salía como
    narrativa juvenil por el nodo raíz del público (2026-11-16). Un libro de no ficción sin otro género de ficción
    queda con su público «juvenil» y sin «narrativa-juvenil»; una novela juvenil la conserva."""

    @staticmethod
    def catalogue(cats, title='Manifiesto de prueba'):
        base = copy.deepcopy(DATA)
        book = {'id': 'isbn-9780000000001', 'isbn13': '9780000000001', 'titulo': title,
                'estado': 'publicado', 'fuente_bibliografica_url': 'https://www.amazon.es/dp/B000000001'}
        base['libros'].append(book)
        base['libro_categorias'] += [{'libro_id': book['id'], 'categoria_id': c} for c in cats]
        return base, book['id']

    def test_non_fiction_loses_juvenile_novel_and_keeps_the_audience(self):
        data, ident = self.catalogue(['comic-y-novela-grafica', 'filosofia', 'juvenil', 'narrativa-juvenil'])
        repair_classification(data, '2026-11-16')
        got = labels(data)[ident]
        self.assertNotIn('narrativa-juvenil', got)
        self.assertTrue({'filosofia', 'juvenil'} <= got, got)

    def test_a_node_genre_dropped_later_still_repairs_the_audience(self):
        # «aventuras» salía del nodo (la materia no la respalda): al quitarla, la novela juvenil queda sola con la
        # no ficción y el público se repara en la segunda pasada.
        data, ident = self.catalogue(['aventuras', 'filosofia', 'juvenil', 'narrativa-juvenil'])
        book = next(b for b in data['libros'] if b['id'] == ident)
        book['descripcion_breve'] = 'Ensayo. La editorial la incluye en filosofía, juvenil.'
        repair_classification(data, '2026-11-16')
        got = labels(data)[ident]
        self.assertNotIn('aventuras', got)
        self.assertNotIn('narrativa-juvenil', got)
        self.assertTrue({'filosofia', 'juvenil'} <= got, got)

    def test_the_genre_fallback_does_not_restore_the_removed_juvenile_novel(self):
        # «nutricion-y-bienestar» es temática, no género: sin la novela juvenil el libro queda sin género y el
        # respaldo la deducía otra vez de «juvenil».
        data, ident = self.catalogue(['nutricion-y-bienestar', 'juvenil', 'narrativa-juvenil'])
        book = next(b for b in data['libros'] if b['id'] == ident)
        book['descripcion_breve'] = 'Divulgación. La editorial la incluye en alimentación saludable, juvenil.'
        for cat in data['categorias']:  # como la declara RULES: temática
            if cat['id'] == 'nutricion-y-bienestar':
                cat['tipo'] = 'tematica'
        for _ in range(2):
            repair_classification(data, '2026-11-16')
            got = labels(data)[ident]
            self.assertNotIn('narrativa-juvenil', got)
            self.assertTrue({'nutricion-y-bienestar', 'juvenil'} <= got, got)

    def test_juvenile_novel_keeps_its_genre(self):
        for cats in (['narrativa-juvenil', 'juvenil'], ['narrativa-juvenil', 'historia', 'aventuras', 'juvenil']):
            with self.subTest(cats):
                data, ident = self.catalogue(cats, 'La isla de prueba')  # «manifiesto» en el título es no ficción
                repair_classification(data, '2026-11-16')
                self.assertIn('narrativa-juvenil', labels(data)[ident])

    def test_published_catalogue_has_no_juvenile_novel_that_is_only_non_fiction(self):
        data = copy.deepcopy(DATA)
        repair_classification(data)
        wrong = [b for b, got in labels(data).items() if 'narrativa-juvenil' in got
                 and got & NON_FICTION_GENRES and not got & (FICTION_GENRES - {'narrativa-juvenil'})
                 and AMAZON_SOURCE in (BOOKS.get(b, {}).get('fuente_bibliografica_url') or '')]
        self.assertEqual(wrong, [])


if __name__ == '__main__':
    unittest.main()
