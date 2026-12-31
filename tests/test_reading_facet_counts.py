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

    def test_special_editions_are_counted_with_the_badge_rule(self):
        books = [dict(book('a', 'novela', '2026-11-01'), titulo='Dune (Edición coleccionista)'),
                 dict(book('b', 'novela', '2026-11-01'), titulo='La edición de textos'),
                 dict(book('c', 'novela', '2026-12-01'), titulo='El Hobbit. Edición ilustrada')]
        counts = m.facet_counts(self.data, books, '2026-11-13')
        self.assertEqual(counts[('edicion', m.SPECIAL_EDITION)], 1)
        for b in books:
            cats = m.card_attr_pairs(dict(b, autores=[]), m.categories(self.data, b), '2026-11-13')
            has = m.SPECIAL_EDITION in dict(cats)['data-categories'].split()
            self.assertEqual(has, bool(m.edition_badge(b)), b['titulo'])

    def test_special_edition_from_synopsis_is_filtered_too(self):
        # El filtro sale del mismo detector que la banda: una sinopsis «en una edición de lujo» cuenta igual.
        b = dict(book('s', 'novela', '2026-11-01'), titulo='Guerra mundial Z',
                 sinopsis_completa='El número 1 del New York Times regresa en una edición de lujo.')
        self.assertEqual(m.facet_counts(self.data, [b], '2026-11-13')[('edicion', m.SPECIAL_EDITION)], 1)
        cats = m.card_attr_pairs(dict(b, autores=[]), m.categories(self.data, b), '2026-11-13')
        self.assertIn(m.SPECIAL_EDITION, dict(cats)['data-categories'].split())
        self.assertTrue(m.edition_badge(b))

    def test_filter_reads_only_special_editions(self):
        # Decisión de David 24/12: la casilla dice «Ediciones especiales», sin «Solo», y se oculta sin ninguna.
        html = m.facet_group('edicion', 'Edición', [(m.SPECIAL_EDITION, 'Ediciones especiales')],
                             counts={('edicion', m.SPECIAL_EDITION): 7})
        self.assertIn('>Ediciones especiales<', html)
        self.assertIn(f'value="{m.SPECIAL_EDITION}"', html)
        source = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertIn("[(SPECIAL_EDITION, 'Todas las ediciones especiales'), *", source)

    def test_sagas_cuenta_tambien_los_tomos_por_salir(self):
        # Marcar «Sagas» pasa la vista a todos (#3216): su número era el de los publicados y al marcarla salían más.
        books = [book('a', 'novela', '2026-11-01'), book('b', 'novela', '2026-12-01'), book('c', 'novela', '2026-11-01')]
        antes = dict(m.EN_SAGA)
        m.EN_SAGA.update({'a': 'Dune|0001', 'b': 'Dune|0002'})
        try:
            counts = m.facet_counts(self.data, books, '2026-11-13')
        finally:
            m.EN_SAGA.clear()
            m.EN_SAGA.update(antes)
        self.assertEqual(counts[('saga', m.DE_SAGA)], 2)
        self.assertEqual(counts[('genero', 'novela')], 2)

    def test_facet_box_prints_the_count(self):
        html = m.facet_group('genero', 'Género', [('novela', 'Novela'), ('poesia', 'Poesía')],
                             counts={('genero', 'novela'): 411})
        self.assertIn('<span>Novela</span><small data-facet-count>(411)</small>', html)
        self.assertIn('<span>Poesía</span><small data-facet-count>(0)</small>', html)

    def test_facet_box_separa_los_miles_como_la_web_al_filtrar(self):
        html = m.facet_group('formato', 'Formato', [('tapa-blanda', 'Tapa blanda'), ('kindle', 'Kindle')],
                             counts={('formato', 'tapa-blanda'): 19980, ('formato', 'kindle'): 999})
        self.assertIn('<small data-facet-count>(19.980)</small>', html)
        self.assertIn('<small data-facet-count>(999)</small>', html)


class BuiltHubTests(unittest.TestCase):
    def test_built_hub_has_every_facet_counted(self):
        html = (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
        boxes = re.findall(r'<small data-facet-count>([^<]*)</small>', html)
        self.assertTrue(boxes)
        self.assertEqual([b for b in boxes if not re.fullmatch(r'\((?:\d{1,3}(?:\.\d{3})*)\)', b)], [])

    def test_valor_repetido_una_sola_casilla(self):
        # #2042: dos nombres de grupo con el mismo slug repetían el id del input (pa11y en /autores/).
        html = m.facet_group('editorial', 'Grupo editorial',
                             [('editorial-grupo-anaya', 'Grupo Anaya'), ('editorial-planeta', 'Planeta'),
                              ('editorial-grupo-anaya', 'Grupo ANAYA')])
        ids = re.findall(r'id="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)), ids)
        self.assertIn('>Grupo Anaya<', html)
        self.assertNotIn('Grupo ANAYA', html)




class IdDeCasillaTests(unittest.TestCase):
    """El estado va en el hash (#tipo=fantasia): si una casilla lleva ese id, el navegador salta a ella al volver atrás."""

    def test_el_id_no_coincide_con_el_hash_del_filtro(self):
        html = m.facet_group('tipo', 'Género', [('fantasia', 'Fantasía'), ('terror', 'Terror')])
        self.assertEqual(re.findall(r'id="([^"]+)" name', html), [m.ID_CASILLA + 'tipo=fantasia', m.ID_CASILLA + 'tipo=terror'])

    def test_el_js_crea_las_casillas_con_el_mismo_id(self):
        js = (Path(__file__).resolve().parents[1] / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        self.assertIn("input.id = '" + m.ID_CASILLA + "' + k + '=' + value;", js)

    def test_ninguna_pagina_ni_generador_usa_el_hash_como_id(self):
        rutas = [ROOT / 'atlas-literario/index.html', ROOT / 'convocatorias-escritores/index.html', *(ROOT / 'scripts').glob('*.py')]
        malas = [r.name for r in rutas if re.search(r'type="checkbox" id="(?:[a-z_]+|\{\w+\})=', r.read_text(encoding='utf-8'))]
        self.assertEqual(malas, [])


class GenreSectionTests(unittest.TestCase):
    """Géneros bajo su tipo de libro (David, 21/12): cada género va bajo el tipo que más libros le da."""

    def test_el_genero_va_bajo_el_tipo_con_mas_libros(self):
        counts = {('seccion', 'fantasia', 'juvenil'): 3, ('seccion', 'fantasia', 'novela'): 7, ('seccion', 'cocina', 'cocina'): 2}
        types = [('novela', 'Novela'), ('cocina', 'Cocina'), ('juvenil', 'Juvenil')]
        self.assertEqual(m.genre_sections(counts, types), {'fantasia': 'novela', 'cocina': 'cocina'})

    def test_subtitulo_por_tipo_y_casillas_con_su_seccion(self):
        counts = {('genero', 'fantasia'): 7, ('genero', 'cocina'): 2, ('genero', 'raro'): 1}
        html = m.facet_group('genero', 'Género', [('cocina', 'Cocina'), ('fantasia', 'Fantasía'), ('raro', 'Raro')], counts=counts,
                             sections=([('novela', 'Novela'), ('cocina', 'Cocina')], {'fantasia': 'novela', 'cocina': 'cocina'}))
        heads = re.findall(r'data-section-head="([^"]+)"', html)
        self.assertEqual(heads, ['novela', 'cocina', 'otros'])
        self.assertLess(html.index('data-section-head="novela"'), html.index('value="fantasia"'))
        self.assertIn('data-section="cocina"><input type="checkbox" id="casilla-genero=cocina"', html)


if __name__ == '__main__':
    unittest.main()
