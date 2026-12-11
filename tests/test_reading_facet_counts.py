"""Filtros del catálogo con número desde el HTML inicial.

Origen: 13/11/2026. «Novela» aparecía sin «(411)» hasta que se tocaba un control, porque el JS solo descarga el
catálogo completo (y recuenta) tras la primera interacción. La build escribe los recuentos de la vista por defecto."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def book(i, cat, date, fmt='tapa-blanda'):
    return {'id': i, 'slug': i, 'estado': 'publicado', 'fecha_publicacion': date, 'formato_edicion': fmt, '_cat': cat}


class FacetCountTests(unittest.TestCase):
    def setUp(self):
        self.data = {'categorias': [{'id': 'novela', 'tipo': 'genero', 'nombre': 'Novela'}]}
        self.orig = m.categories, m.book_group, m.public, m.purchase_formats
        m.categories = lambda data, b, index=None: [{'id': b['_cat'], 'tipo': 'genero'}]
        m.book_group = lambda cats, book=None: 'ficcion'
        m.public = lambda cats: cats
        m.purchase_formats = lambda b: []

    def tearDown(self):
        m.categories, m.book_group, m.public, m.purchase_formats = self.orig

    def test_counts_only_books_already_out_on_the_data_date(self):
        books = [book('a', 'novela', '2026-11-01'), book('b', 'novela', '2026-11-13'),
                 book('c', 'novela', '2026-12-01'), book('d', 'novela', '2026-10-01', 'ebook')]
        counts = m.facet_counts(self.data, books, '2026-11-13')
        self.assertEqual(counts[('genero', 'novela')], 3)
        self.assertEqual(counts[('grupo', 'ficcion')], 3)
        self.assertEqual(counts[('formato', 'tapa-blanda')], 2)
        self.assertEqual(counts[('formato', 'ebook')], 1)

    def test_partial_dates_use_their_first_day(self):
        books = [{'id': 'm', 'fecha_publicacion_parcial': '2026-11', '_cat': 'novela'},
                 {'id': 'y', 'anio_publicacion': 2027, '_cat': 'novela'}]
        self.assertEqual(m.facet_counts(self.data, books, '2026-11-13')[('genero', 'novela')], 1)

    def test_facet_box_prints_the_count(self):
        html = m.facet_group('genero', 'Género', [('novela', 'Novela'), ('poesia', 'Poesía')],
                             counts={('genero', 'novela'): 411})
        self.assertIn('<span>Novela</span><small data-facet-count>(411)</small>', html)
        self.assertIn('<span>Poesía</span><small data-facet-count>(0)</small>', html)


    def test_html_inicial_sale_plegado_como_lo_deja_el_js(self):
        # 11/12: el JS no hidrata hasta la primera interacción, así que el pliegue a FACET_LIMIT opciones tiene que venir
        # en el HTML: las de más libros primero, el resto con is-collapsed y el botón «Ver todas».
        opts = [(f'g{i}', f'G{i}') for i in range(10)]
        counts = {('genero', f'g{i}'): i * 10 for i in range(10)}
        html = m.facet_group('genero', 'Género', opts, counts=counts)
        order = re.findall(r'value="(g\d)"', html)
        self.assertEqual(order, [f'g{i}' for i in range(9, -1, -1)])
        folded = re.findall(r'<label class="catalogue-check is-collapsed"><input[^>]*value="(g\d)"', html)
        self.assertEqual(folded, order[m.FACET_LIMIT:])
        self.assertIn('data-facet-more aria-expanded="false">Ver todas (9)</button></details>', html)

    def test_con_una_de_mas_no_hay_boton(self):
        opts = [(f'g{i}', f'G{i}') for i in range(m.FACET_LIMIT + 1)]
        html = m.facet_group('genero', 'Género', opts, counts={('genero', v): 1 for v, _ in opts})
        self.assertNotIn('is-collapsed', html)
        self.assertNotIn('data-facet-more', html)

    def test_orden_fijo_solo_manda_vacias_al_final(self):
        opts = [('a', 'A'), ('b', 'B'), ('c', 'C')]
        html = m.facet_group('formato', 'Formato', opts, counts={('formato', 'a'): 0, ('formato', 'b'): 1, ('formato', 'c'): 9})
        self.assertEqual(re.findall(r'value="(\w)"', html), ['b', 'c', 'a'])


class BuiltHubTests(unittest.TestCase):
    def test_built_hub_has_every_facet_counted(self):
        html = (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
        boxes = re.findall(r'<small data-facet-count>([^<]*)</small>', html)
        self.assertTrue(boxes)
        self.assertEqual([b for b in boxes if not re.fullmatch(r'\(\d+\)', b)], [])

    def test_valor_repetido_una_sola_casilla(self):
        # #2042: dos nombres de grupo con el mismo slug repetían el id del input (pa11y en /autores/).
        html = m.facet_group('editorial', 'Grupo editorial',
                             [('editorial-grupo-anaya', 'Grupo Anaya'), ('editorial-planeta', 'Planeta'),
                              ('editorial-grupo-anaya', 'Grupo ANAYA')])
        ids = re.findall(r'id="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertIn('>Grupo Anaya<', html)
        self.assertNotIn('Grupo ANAYA', html)


if __name__ == '__main__':
    unittest.main()
