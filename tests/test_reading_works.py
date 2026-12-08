"""Registro de obras: ids estables entre cargas y JSON-LD de obra solo para las verificadas."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


works = load('reading_works_test', 'scripts/reading-works.py')
builder = load('reading_catalogue_works_test', 'scripts/build-reading-catalogue.py')


def book(i, titulo, autor='Orwell', idioma='es'):
    return {'id': i, 'slug': i, 'titulo': titulo, 'autores': [autor], 'idioma': idioma}


def run(registry, books):
    return works.update(registry, works.groups(books, builder), builder._plain)


class WorksRegistryTest(unittest.TestCase):
    def test_ids_estables_aunque_cambie_el_orden_o_lleguen_ediciones(self):
        reg = {'ediciones': {}, 'obras': {}}
        run(reg, [book('a', '1984'), book('b', '1984 (Bolsillo)'), book('x', 'Rebelión en la granja'),
                  book('y', 'Rebelión en la granja (Booket)')])
        primero = dict(reg['ediciones'])
        # Otro orden, una edición más y un título nuevo para la principal: nada se renumera.
        run(reg, [book('y', 'Rebelión en la granja (Booket)'), book('x', 'Rebelión en la granja'),
                  book('c', '1984 (Edición especial)'), book('b', '1984 (Bolsillo)'), book('a', '1984')])
        for k, v in primero.items():
            self.assertEqual(reg['ediciones'][k], v)
        self.assertEqual(reg['ediciones']['c'], primero['a'])
        self.assertEqual(len(reg['obras']), 2)

    def test_al_unirse_dos_obras_gana_la_mas_antigua(self):
        reg = {'ediciones': {'a': 'w_000007', 'b': 'w_000003'}, 'obras': {'w_000007': {'titulo': '1984', 'autores': ['Orwell']},
                                                                          'w_000003': {'titulo': '1984', 'autores': ['Orwell']}}}
        run(reg, [book('a', '1984'), book('b', '1984 (Bolsillo)')])
        self.assertEqual({reg['ediciones']['a'], reg['ediciones']['b']}, {'w_000003'})

    def test_entregas_numeradas_y_otros_autores_no_se_juntan(self):
        found = works.groups([book('a', 'Saga (Libro 1)'), book('b', 'Saga (Libro 2)'), book('c', '1984'),
                              book('d', '1984', autor='Otro')], builder)
        self.assertEqual(found, [])

    def test_otro_idioma_o_una_adaptacion_quedan_probables(self):
        reg = {'ediciones': {}, 'obras': {}}
        run(reg, [book('a', '1984'), book('b', '1984 (Bolsillo)', idioma='en'),
                  book('x', 'La isla del tesoro', autor='Stevenson'), book('y', 'La isla del tesoro (Adaptación)', autor='Stevenson')])
        self.assertEqual({o['estado'] for o in reg['obras'].values()}, {'probable'})

    def test_json_ld_solo_para_obras_verificadas_con_dos_ediciones_publicadas(self):
        books = [book('a', '1984'), book('b', '1984 (Bolsillo)'), book('x', 'Isla'), book('y', 'Isla (Bolsillo)'), book('z', 'Sola')]
        registry = {'ediciones': {'a': 'w_000001', 'b': 'w_000001', 'x': 'w_000002', 'y': 'w_000002', 'z': 'w_000003'},
                    'obras': {'w_000001': {'estado': 'verificada', 'titulo': '1984', 'autores': ['Orwell']},
                              'w_000002': {'estado': 'probable', 'titulo': 'Isla', 'autores': ['Orwell']},
                              'w_000003': {'estado': 'verificada', 'titulo': 'Sola', 'autores': ['Orwell']}}}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'data').mkdir()
            (Path(tmp) / works.WORKS).write_text(json.dumps(registry), encoding='utf-8')
            editions, work_of = builder.load_works(Path(tmp), books)
        self.assertEqual(set(work_of), {'a', 'b'})
        builder.WORK_EDITIONS.clear()
        builder.WORK_EDITIONS.update(editions)
        builder.WORK_OF.clear()
        builder.WORK_OF.update(work_of)
        try:
            obra = builder.work_schema(books[1])['exampleOfWork']
            # Anidada: la página conserva un único Book de primer nivel (la edición).
            self.assertEqual(obra['@type'], 'Book')
            self.assertEqual(obra['@id'], builder.SITE + '/id/obras/w_000001#work')
            self.assertEqual(obra['workExample'], [{'@id': builder.SITE + builder.url(books[0]) + '#book'}])
            self.assertNotIn('isbn', obra)
            self.assertEqual(builder.work_schema(books[2]), {})
        finally:
            builder.WORK_EDITIONS.clear()
            builder.WORK_OF.clear()

    def test_registro_publicado_al_dia(self):
        """El registro versionado ya incluye las obras del catálogo actual (la carga lo actualiza antes del builder)."""
        self.assertEqual(works.main(['--comprobar']), 0)


class NeverBlocksTheLoadTest(unittest.TestCase):
    """La carga llama a reading-works.py antes del builder: un fallo conserva el registro y no tumba el lote."""

    def test_a_failure_keeps_the_registry_and_exits_zero(self):
        original = works.refresh

        def boom(check):
            raise KeyError('titulo')

        works.refresh = boom
        try:
            self.assertEqual(works.main([]), 0)
            with self.assertRaises(KeyError):
                works.main(['--comprobar'])  # la comprobación sí falla a la vista
        finally:
            works.refresh = original


if __name__ == '__main__':
    unittest.main()
