"""Un libro infantil es infantil ante todo: sin terror, romance ni poesía de adultos; temporadas solo por título; GPT corrige."""
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_taxonomy as tax  # noqa: E402


def catalogue(*books):
    """books: (id, titulo, categorías)."""
    ids = sorted({c for _i, _t, cats in books for c in cats})
    return {'categorias': [{'id': c, 'slug': c, 'nombre': c, 'tipo': 'genero', 'orden': 1, 'activa': True} for c in ids],
            'libros': [{'id': i, 'titulo': t, 'estado': 'publicado'} for i, t, _c in books],
            'libro_categorias': [{'libro_id': i, 'categoria_id': c} for i, _t, cats in books for c in cats]}


def cats_of(data, book_id):
    return {r['categoria_id'] for r in data['libro_categorias'] if r['libro_id'] == book_id}


class ChildrenGenreTests(unittest.TestCase):
    def test_infantil_drops_adult_genres(self):
        data = catalogue(('a', 'El lago de los monstruos (INFANTIL)', ['infantil', 'terror']),
                         ('b', 'Los tres cerditos (Pop-up)', ['infantil', 'poesia', 'romance']))
        tax.repair_classification(data)
        self.assertEqual(cats_of(data, 'a'), {'infantil'})
        self.assertEqual(cats_of(data, 'b'), {'infantil'})

    def test_verse_title_keeps_poetry_and_juvenile_keeps_terror(self):
        data = catalogue(('a', 'Poemas para niños', ['infantil', 'poesia']),
                         ('b', 'Noches de miedo', ['infantil', 'juvenil', 'terror']),
                         ('c', 'La casa maldita', ['terror']))
        tax.repair_classification(data)
        self.assertEqual(cats_of(data, 'a'), {'infantil', 'poesia'})
        self.assertEqual(cats_of(data, 'b'), {'infantil', 'juvenil', 'terror'})
        self.assertEqual(cats_of(data, 'c'), {'terror'})

    def test_keyword_seasons_are_purged_from_data(self):
        """Temporada puesta por palabra clave (no la nombra el título ni la colección): fuera, y su categoría vacía también."""
        data = catalogue(('a', 'Cuento', ['fantasia', 'halloween']))
        for c in data['categorias']:
            c['tipo'] = 'temporada' if c['id'] == 'halloween' else c['tipo']
        tax.repair_classification(data)
        self.assertNotIn('halloween', cats_of(data, 'a'))
        self.assertFalse([c for c in data['categorias'] if c['tipo'] == 'temporada'])

    def test_seasons_come_from_title_or_collection(self):
        """Temporadas de nuevo (David, 17/12), pero solo si el título o la colección las nombran."""
        data = catalogue(('a', 'Un cuento de Navidad', ['narrativa']), ('b', 'La isla de Pascua', ['historia']),
                         ('c', 'Educar sin gritos', ['familia-y-crianza']), ('d', 'Mi primer libro', ['infantil']),
                         ('e', 'Cofradías de Sevilla: la Semana Santa', ['historia']), ('f', 'El misterio de Halloween', ['terror']))
        data['libros'][3]['coleccion'] = 'Cuentos de Navidad'
        data['libros'][5]['categorias_excluidas'] = ['halloween']
        tax.repair_classification(data)
        self.assertIn('navidad', cats_of(data, 'a'))
        self.assertIn('navidad', cats_of(data, 'd'))
        self.assertIn('semana-santa', cats_of(data, 'e'))
        self.assertFalse({'navidad', 'semana-santa', 'halloween', 'san-valentin'} & (cats_of(data, 'b') | cats_of(data, 'c')))
        self.assertNotIn('halloween', cats_of(data, 'f'))
        seasons = {c['id']: c for c in data['categorias'] if c['tipo'] == 'temporada'}
        self.assertEqual(set(seasons), {'navidad', 'semana-santa'})
        self.assertEqual(seasons['navidad']['nombre'], 'Navidad')
        before = json.dumps(data, sort_keys=True)
        tax.repair_classification(data)
        self.assertEqual(json.dumps(data, sort_keys=True), before, 'sync_seasons no es idempotente')

    def test_seasons_marked_by_the_ficha(self):
        """La ficha (21/12) marca temporadas sin patrón (verano, Día de la Madre) y las que el título no nombra; las
        que no están en la lista, sobran del máximo o no tienen criterio (Semana Santa) se ignoran."""
        data = catalogue(('a', 'El verano en que me enamoré', ['romance']), ('b', 'Mamá, ¿me cuentas tu historia?', ['narrativa']),
                         ('c', 'Drácula', ['terror']), ('d', 'Alas de sangre', ['fantasia']), ('e', 'Noche de Reyes', ['teatro']))
        opinions = {'a': {'temporadas_gpt': ['verano']}, 'b': {'temporadas_gpt': ['Dia de la madre', 'inventada']},
                    'c': {'temporadas_gpt': ['halloween', 'navidad', 'reyes']}, 'd': {'temporadas_gpt': []},
                    'e': {'temporadas_gpt': ['semana-santa']}}
        by_book = {b['id']: cats_of(data, b['id']) for b in data['libros']}
        tax.sync_seasons(data, by_book, opinions)
        self.assertIn('verano', cats_of(data, 'a'))
        self.assertIn('dia-madre', cats_of(data, 'b'))
        self.assertFalse(cats_of(data, 'c') & tax.SEASON_IDS, 'tres temporadas: la ficha no aplicó el criterio')
        self.assertFalse(cats_of(data, 'd') & tax.SEASON_IDS)
        self.assertFalse(cats_of(data, 'e') & tax.SEASON_IDS, 'Noche de Reyes (Shakespeare) no es de Reyes Magos')
        self.assertEqual(tax.opinion_seasons(None), None)
        self.assertEqual(tax.opinion_seasons(['Reyes', 'reyes']), ['reyes'])
        self.assertNotIn('semana-santa', tax.SEASON_CRITERIA)
        self.assertTrue(set(tax.SEASON_CRITERIA) <= tax.SEASON_IDS)

    def test_infantil_is_the_primary_tag(self):
        order = sorted([{'id': 'terror', 'tipo': 'genero', 'orden': 1}, {'id': 'infantil', 'tipo': 'genero', 'orden': 99}],
                       key=tax.category_priority)
        self.assertEqual(order[0]['id'], 'infantil')

    def test_second_opinion_corrects_audience_and_genre(self):
        data = catalogue(('a', 'Ana y el bosque', ['fantasia']), ('b', 'Dos', ['fantasia', 'infantil']), ('c', 'Tres', ['fantasia']))
        data['categorias'].append({'id': 'infantil', 'slug': 'infantil', 'nombre': 'i', 'tipo': 'genero', 'orden': 1, 'activa': True})
        data['categorias'].append({'id': 'humor', 'slug': 'humor', 'nombre': 'h', 'tipo': 'genero', 'orden': 1, 'activa': True})
        why = 'La sinopsis cuenta una aventura para primeros lectores'
        opinions = {'a': {'genero_gpt': 'Infantil', 'publico_gpt': 'infantil', 'coincide': False, 'motivo': why},
                    'b': {'genero_gpt': 'Humor', 'publico_gpt': 'infantil', 'coincide': True, 'motivo': ''},
                    'c': {'genero_gpt': 'Humor', 'publico_gpt': 'adultos', 'coincide': False, 'motivo': ''}}
        by_book = {'a': {'fantasia'}, 'b': {'fantasia', 'infantil'}, 'c': {'fantasia'}}
        self.assertEqual(tax.apply_second_opinion(data, by_book, opinions), ['a'])  # sin motivo o coincide, nada
        self.assertIn('infantil', cats_of(data, 'a'))
        self.assertNotIn('humor', cats_of(data, 'c'))

    def test_last_resort_gives_a_genre(self):
        self.assertEqual(tax.last_resort_genre({'titulo': 'Gatos cuquis para colorear'}, {'tema-naturaleza'}), 'ocio-y-aficiones')
        self.assertEqual(tax.last_resort_genre({'titulo': 'Los tres cuentos'}, {'tema-amistad'}), 'infantil')
        self.assertEqual(tax.last_resort_genre({'titulo': 'Forjando la Edad Media'}, {'epoca-edad-media'}), 'ensayo')
        self.assertIsNone(tax.last_resort_genre({'titulo': 'X'}, set()))

    def test_children_brands_become_children_books(self):
        data = {'categorias': [], 'libro_categorias': [], 'libros': [
            {'id': 'a', 'titulo': 'Stitch. Mi libro para llevar', 'editorial': 'Libros Disney'},
            {'id': 'b', 'titulo': 'El libro de la selva: Walt Disney. La creación de una obra maestra', 'editorial': 'X'},
            {'id': 'c', 'titulo': 'Boni vs. Mono 9', 'editorial': 'Destino Infantil & Juvenil'},
            {'id': 'd', 'titulo': 'Brianna se supera', 'editorial': 'Alfaguara Infantil'},
            {'id': 'e', 'titulo': 'Bluey. Pack', 'editorial': 'Beascoa'}]}
        by_book = {'a': {'aventuras'}, 'b': {'aventuras'}, 'c': {'aventuras'}, 'd': set(), 'e': {'juvenil'}}
        self.assertEqual(tax.repair_children_brands(data, by_book), ['a', 'd'])
        self.assertIn('infantil', by_book['a'])
        self.assertNotIn('infantil', by_book['b'])

    def test_published_catalogue_has_no_adult_genre_on_children_or_seasons(self):
        data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        by_book = {}
        for r in data['libro_categorias']:
            by_book.setdefault(r['libro_id'], set()).add(r['categoria_id'])
        bad = [(b['id'], sorted(tax.children_drop(b, by_book.get(b['id'], set())))) for b in data['libros']
               if tax.children_drop(b, by_book.get(b['id'], set()))]
        self.assertEqual(bad, [], 'Un libro infantil lleva género de adultos: ejecuta reading_taxonomy.repair_classification')
        self.assertEqual(tax.repair_children_brands(json.loads(json.dumps(data)), {k: set(v) for k, v in by_book.items()}), [],
                         'Libro de marca infantil sin etiqueta infantil: ejecuta reading_taxonomy.repair_classification')
        # Una ficha reescrita puede quitar la temporada que puso la anterior; la carga la retira horas después (25/12, dos
        # libros de «halloween»). Se mira el resultado de ese repaso, que además no debe dejar nada para una segunda pasada.
        tax.sync_seasons(data, by_book)
        self.assertEqual(tax.sync_seasons(data, by_book), [], 'sync_seasons no es idempotente')
        seasons = {c['id'] for c in data['categorias'] if c.get('tipo') == 'temporada'}
        stray = [(b['id'], sorted(by_book.get(b['id'], set()) & seasons)) for b in data['libros']
                 if by_book.get(b['id'], set()) & seasons - (tax.season_ids(b) - set(b.get('categorias_excluidas', [])))]
        self.assertEqual(stray, [], 'Temporada que no nombra el título ni la colección: ejecuta reading_taxonomy.repair_classification')
        genres = {c['id'] for c in data['categorias'] if c.get('tipo') == 'genero'}
        bare = [b['id'] for b in data['libros'] if b.get('estado') == 'publicado' and not by_book.get(b['id'], set()) & genres]
        self.assertEqual(bare, [], 'Libros publicados sin género: ' + ' '.join(bare[:20]))


if __name__ == '__main__':
    unittest.main()
