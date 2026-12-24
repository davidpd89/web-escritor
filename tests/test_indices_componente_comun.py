"""Los índices de autores y de editoriales usan el MISMO componente que el catálogo (render_hub_index).

14/12/2026: el índice de editoriales iba aparte (formulario `data-index-filters`, lista `catalogue-author-books`, JS y
CSS propios) y se quedaba atrás cada vez que se mejoraba el de autores. Ahora los dos salen de `render_hub_index`, que
reutiliza el filtro, la tarjeta, la ordenación y la paginación del catálogo. Este test falla si un índice vuelve a tener
su propio constructor o su propio JS, o si el esqueleto HTML de los dos deja de coincidir. Sin red.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'scripts' / 'build-reading-catalogue.py').read_text(encoding='utf-8')
SPEC = importlib.util.spec_from_file_location('brc_indices', ROOT / 'scripts' / 'build-reading-catalogue.py')
BRC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRC)


def body(name):
    start = SOURCE.index(f'def {name}(')
    return SOURCE[start:SOURCE.index('\ndef ', start + 5)]


class IndicesComponenteComunTests(unittest.TestCase):
    def test_los_dos_indices_delegan_en_el_constructor_comun(self):
        for name in ('render_authors_index', 'render_publishers_index'):
            self.assertIn('render_hub_index(', body(name), name)
            self.assertLess(len(body(name).splitlines()), 12, f'{name} debe ser una envoltura fina, no otro constructor')

    def test_solo_hay_un_constructor_de_indice(self):
        constructores = re.findall(r'^def (render_\w*index\w*)\(', SOURCE, re.M)
        # categorías es un árbol de secciones como géneros (#2796), no un directorio filtrable.
        permitidos = {'render_hub_index', 'render_authors_index', 'render_publishers_index', 'render_genres_index', 'render_categories_index', 'render_llms_index'}
        self.assertLessEqual(set(constructores), permitidos, 'un índice nuevo debe usar render_hub_index, no su propio constructor')

    def test_el_indice_de_editoriales_no_vuelve_a_su_formulario_ni_js_propios(self):
        for old in ('data-index-filters', 'catalogue-author-books" data-index-list', 'catalogue-authors.js', 'catalogue-authors.css', '_index_select'):
            self.assertNotIn(old, body('render_publishers_index') + body('render_hub_index') + body('filter_panel'), old)

    def test_el_filtro_es_el_del_catalogo(self):
        panel = body('filter_panel')
        self.assertNotIn('index=', panel.split('\n')[0])
        self.assertIn('data-catalogue-filters', panel)

    def test_el_esqueleto_html_de_autores_y_editoriales_coincide(self):
        books = [{'id': 'b1', 'titulo': 'Libro', 'isbn13': '9780000000002', 'autores': ['Ana Autora'], 'fecha_publicacion': '2020-01-01',
                  'fecha_actualizacion': '2020-01-01', 'editorial_catalogo_slug': 'sello'}]
        rows = [{'name': 'Sello', 'books': books, 'groups': ['novela'], 'categories': ['novela'], 'pairs': [('grupo', 'novela')],
                 'genres': [], 'dates': ['2020-01-01'], 'latest': '2020-01-01', 'upcoming': [], 'latest_label': '2020', 'upcoming_label': '',
                 'score': 10, 'owners': ['Sellos independientes'], 'owner': 'Sellos independientes', 'authors': 1,
                 'p': {'slug': 'sello', 'nombre': 'Sello', 'grupo': 'Sello'}}]
        spec = BRC.publisher_hub_spec()
        card = BRC.publisher_card.__code__
        self.assertIn('catalogue-card', body('publisher_card'))
        self.assertIn('data-catalogue-book', body('publisher_card'))
        self.assertIn('data-catalogue-book', body('author_card'))
        for key in ('base', 'noun_one', 'noun_many', 'card', 'sorts', 'schema_item', 'search_label', 'min_owners'):
            self.assertIn(key, spec)
            self.assertIn(key, BRC.author_hub_spec())
        self.assertIsNotNone(card)
        self.assertEqual(set(spec) ^ set(BRC.author_hub_spec()), {'page_size'}, 'los dos spec describen lo mismo salvo el tamaño de página')
        self.assertEqual(rows[0]['name'], 'Sello')

    def test_los_dos_indices_comparten_filtro_y_recuentos(self):
        rows = [{'categories': ['editorial-a', 'editorial-b'], 'groups': ['novela'], 'owners': ['A', 'B'], 'dates': ['2020-01-01'], 'latest': '2020-01-01',
                 'pairs': [('editorial', 'editorial-a'), ('editorial', 'editorial-b')], 'genres': []}] * 6
        data = {'categorias': []}
        counts = BRC.hub_facet_counts(rows)
        autores = BRC.render_hub_filters(data, rows, counts, BRC.author_hub_spec())
        sellos = BRC.render_hub_filters(data, rows, counts, BRC.publisher_hub_spec())
        for html in (autores, sellos):
            self.assertIn('data-catalogue-filters', html)
            self.assertIn('data-facet-group="grupo"', html)
            self.assertIn('data-filter="q"', html)
        self.assertEqual(BRC.author_facet_counts(rows), counts)

    def test_la_publicacion_admite_las_paginas_de_cada_indice(self):
        # Clase de fallo: un índice paginado nuevo cuyas páginas 2..N la allowlist de publicación rechaza (la carga fallaría).
        spec = importlib.util.spec_from_file_location('pub_refresh', ROOT / 'scripts' / 'publish-reading-refresh.py')
        pub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pub)
        for base in ('recomendaciones/autores/', 'recomendaciones/editoriales/', 'recomendaciones/'):
            self.assertTrue(pub.allowed_path(base + 'pagina/2/index.html'), base)
        for hub in (BRC.author_hub_spec(), BRC.publisher_hub_spec()):
            self.assertTrue(pub.allowed_path(BRC.catalogue_page_url(3, hub['base']).lstrip('/') + 'index.html'), hub['key'])

    def test_un_sello_con_nombre_de_autor_se_distingue_en_el_indice(self):
        # Clase de fallo (CI de #2262): «DK» como Person y como Organization con @id distintos rompe check-canonical-entity-ids.
        autores = {'Ana Autora', 'DK'}
        libros = [{'id': 'b1', 'autores': ['DK'], 'fecha_publicacion': '2020-01-01'}]
        self.assertIn("author_names = {n for b in books for n in b['autores']}", body('publisher_rows'))
        self.assertIn("' (editorial)' if p['nombre'] in author_names", body('publisher_rows'))
        self.assertIn("r['org_name']", body('publisher_hub_spec'))
        self.assertTrue(autores & {n for b in libros for n in b['autores']})

    def test_la_portada_de_la_tarjeta_es_un_enlace_con_alt(self):
        # Clase de fallo (pa11y de #2262, H30.2): una imagen que es lo único del enlace con alt vacío. 77 errores en el índice.
        libro = {'id': 'b1', 'titulo': 'Libro de prueba', 'edicion': 'Rústica', 'isbn13': '9780000000002', 'portada_local': '/assets/reading-covers/isbn-9780000000002.webp',
                 'portada_ancho': 360, 'portada_alto': 545}
        fila = {'p': {'slug': 'sello', 'nombre': 'Sello', 'grupo': 'Sello'}, 'books': [libro], 'groups': ['novela'], 'categories': ['novela'], 'genres': [], 'dates': [],
                'latest': '', 'upcoming': [], 'latest_label': '', 'upcoming_label': '', 'score': 1, 'owner': 'Sellos independientes', 'authors': 1}
        html = BRC.publisher_card(fila, True)
        enlace = re.search(r'<a class="catalogue-card__cover".*?</a>', html, re.S).group(0)
        self.assertRegex(enlace, r'alt="[^"]+"')
        self.assertNotIn('alt=""', enlace)

    def test_el_recuento_estatico_de_la_primera_pagina_es_el_que_pinta_el_js(self):
        # Clase de fallo (CLS 0,10 medido en /recomendaciones/editoriales/, 15/12/2026): el HTML decía «Mostrando 1–866 de 866 sellos»
        # y el JS lo cambiaba a «863 sellos»; el texto largo no cabía junto al enlace de próximos lanzamientos y el bloque
        # saltaba 28 px. Todo texto estático que el JS sustituye debe tener su misma forma.
        rows = [{'latest': '2020-01-01'}] * 1500 + [{'latest': ''}] * 3
        self.assertEqual(BRC.hub_static_count(rows, 'sello', 'sellos', True, 0, 96), '1.500 sellos')
        self.assertEqual(BRC.hub_static_count(rows[:1], 'sello', 'sellos', True, 0, 1), '1 sello')
        self.assertEqual(BRC.hub_static_count(rows, 'sello', 'sellos', False, 96, 96), 'Mostrando 97–192 de 1.503 sellos')  # miles con punto como «1.500 sellos» (ronda 88)
        self.assertIn('hub_static_count(rows, noun1, nounn, first, offset, len(visible))', body('render_hub_index'))
        self.assertNotIn('Mostrando', body('render_hub_index'))

    def test_el_indice_de_editoriales_no_crea_urls_de_paginacion_nuevas(self):
        # Clase de fallo (CI de #2262): recomendaciones/editoriales/pagina/N/ no está en los globs de los workflows congelados
        # y tests/test-ci-content-lane.py lo rechaza. Con la caja actual (y con 10 veces más sellos) cabe en una página.
        self.assertGreaterEqual(BRC.hub_page_size(BRC.publisher_hub_spec()), 3000)
        self.assertEqual(BRC.hub_page_size(BRC.author_hub_spec()), BRC.CATALOGUE_PAGE_SIZE)
        self.assertLessEqual(BRC.PUBLISHER_SEARCH_BOOKS, 50, 'el texto de búsqueda por sello debe seguir acotado (935 KB con todos los ISBN)')


if __name__ == '__main__':
    unittest.main()
