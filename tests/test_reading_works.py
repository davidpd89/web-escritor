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
    return works.update(registry, works.groups(books, builder), builder._plain, published=[b['id'] for b in books])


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

    def test_homonimos_genericos_y_autoria_corporativa_quedan_probables(self):
        """Codex #1978: «La granja | La granja (Pequelaberinto)» de Susaeta son dos libros de actividades distintos."""
        def estado(books):
            reg = {'ediciones': {}, 'obras': {}}
            run(reg, books)
            return [o['estado'] for o in reg['obras'].values()]
        self.assertEqual(estado([book('a', 'La granja', 'Susaeta Ediciones'), book('b', 'La granja (Pequelaberinto)', 'Susaeta Ediciones')]), ['probable'])
        self.assertEqual(estado([book('a', 'Mis animales', 'Ana'), book('b', 'Mis animales (Cuaderno de actividades)', 'Ana')]), ['probable'])
        self.assertEqual(estado([book('a', 'Ética', 'Spinoza'), book('b', 'Ética (Anotada y ampliada)', 'Spinoza')]), ['probable'])
        self.assertEqual(estado([book('a', 'Ética', 'Spinoza', idioma=None), book('b', 'Ética (Bolsillo)', 'Spinoza')]), ['probable'])
        # Una colección, aunque no sea conocida, no cambia la obra.
        self.assertEqual(estado([book('a', 'Siddhartha', 'Hesse'), book('b', 'Siddhartha (Spanish Edition)', 'Hesse')]), ['verificada'])
        self.assertEqual(estado([book('a', 'Orgullo y prejuicio', 'Austen'), book('b', 'Orgullo y prejuicio (Clásicos)', 'Austen')]), ['verificada'])
        self.assertEqual(estado([book('a', 'La sombra del viento', 'Ruiz'), book('b', 'La sombra del viento (Booket)', 'Ruiz')]), ['verificada'])
        self.assertEqual(estado([book('a', 'El nombre de la rosa', 'Eco'), book('b', 'El nombre de la rosa (Lumen)', 'Eco')]), ['verificada'])

    def test_dos_colecciones_de_editorial_no_parten_la_obra(self):
        '''27/12: «Mamá está dormida (Novela)» de Booket y «(Autores Españoles e Iberoamericanos)» de Planeta eran dos obras.'''
        otros = [book(f'o{i}', f'Libro {t} ({c})', autor=f'Autor {t}') for i, (t, c) in enumerate(
            (t, c) for t in ('uno', 'dos', 'tres') for c in ('Novela', 'Iberoamericanos', 'Tus Libros-Selección', 'Tomo I', 'Tomo II', 'Manga Shonen'))]
        obra = [book('a', 'Dormida (Novela)', 'Huerta'), book('b', 'Dormida (Iberoamericanos)', 'Huerta'),
                book('c', 'Dormida (Clásicos a Medida)', 'Huerta'), book('d', 'Dormida (pack con: Dormida | Otra) (Novela)', 'Huerta'),
                book('e', 'Dormida (Tus Libros-Selección)', 'Huerta')]
        aparte = [book('t1', 'Comentario (Tomo I)', 'Yebra'), book('t2', 'Comentario (Tomo II)', 'Yebra'),
                  book('q1', 'Manual (Química)', 'Rodrigo'), book('q2', 'Manual (Hostelería)', 'Rodrigo'),
                  book('m1', 'Hero (novela) (Manga Shonen)', 'Kohei'), book('m2', 'Hero (Manga Shonen)', 'Kohei')]
        self.addCleanup(builder.learn_collections, [])
        self.assertEqual(len(builder.group_editions(obra[:2])), 2)  # sin catálogo no se sabe que son colecciones
        builder.learn_collections(otros + obra + aparte)
        found = works.groups(obra + aparte, builder)
        self.assertEqual([[b['id'] for b in g] for g in found], [['a', 'b', 'e']])
        self.assertEqual(works.state(found[0], works.plain_title(builder)), 'verificada')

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
            self.assertEqual(obra['@id'], 'urn:davidportodiaz:obra:w_000001')
            # Contrato con qa/production-jsonld-link-integrity.mjs: un @id del dominio sin página da 404 en vivo.
            self.assertFalse(obra['@id'].startswith(builder.SITE))
            # Un nodo por cada otra edición (D4 tarea 7: con sus datos; tests/test_comparador_ediciones.py).
            self.assertEqual([x['@id'] for x in obra['workExample']], [builder.SITE + builder.url(books[0]) + '#book'])
            self.assertNotIn('isbn', obra)
            self.assertEqual(builder.work_schema(books[2]), {})
        finally:
            builder.WORK_EDITIONS.clear()
            builder.WORK_OF.clear()

    def test_un_grupo_que_se_parte_suelta_la_edicion_corregida(self):
        """Codex #1978: si una edición deja de agrupar (título corregido), pierde su obra; una retirada la conserva."""
        reg = {'ediciones': {}, 'obras': {}}
        run(reg, [book('a', '1984'), book('b', '1984 (Bolsillo)'), book('c', '1984 (Booket)'), book('r', '1984 (Destino)')])
        wid = reg['ediciones']['a']
        # «c» era «Rebelión en la granja» mal titulado; «r» se retira del catálogo.
        run(reg, [book('a', '1984'), book('b', '1984 (Bolsillo)'), book('c', 'Rebelión en la granja')])
        self.assertNotIn('c', reg['ediciones'])
        self.assertEqual((reg['ediciones']['a'], reg['ediciones']['b'], reg['ediciones']['r']), (wid, wid, wid))

    def test_comprobar_el_registro_real_no_falla(self):
        """Sobre el catálogo real, `--comprobar` responde (0 al día, 1 desfasado). Un registro desfasado no es un
        fallo de la PR: lo actualiza la carga antes del builder, y el builder solo lo lee."""
        self.assertIn(works.main(['--comprobar']), (0, 1))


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
